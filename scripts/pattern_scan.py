#!/usr/bin/env python3
"""pattern_scan.py — IDA-style signature scanner for files and live Windows x64 processes.

Examples:
  python pattern_scan.py --file TARGET.exe --pattern "48 8B 05 ?? ?? ?? ?? 48 85 C0" --json
  python pattern_scan.py --file TARGET.exe --pattern "48 8B 05 ?? ?? ?? ?? 48 85 C0" \
        --rip32 --disp-offset 3 --instr-len 7
  python pattern_scan.py --pid 1234 --module TARGET.exe --pattern "48 8B 05 ?? ?? ?? ?? 48 85 C0"
  python pattern_scan.py --pid 1234 --list-modules
  python pattern_scan.py --self-test

Pattern syntax: hex bytes separated by spaces, "?" / "??" for a full wildcard, "4?" / "?A" for
nibble masks. Scan results are candidates: always check uniqueness and validate at runtime.

Exit codes: 0 = at least one hit; 2 = no hits; 3 = usage/IO error; 4 = self-test failed.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import struct
import sys
from ctypes import wintypes
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

READABLE_PROTECT = {
    0x02,  # PAGE_READONLY
    0x04,  # PAGE_READWRITE
    0x08,  # PAGE_WRITECOPY
    0x20,  # PAGE_EXECUTE_READ
    0x40,  # PAGE_EXECUTE_READWRITE
    0x80,  # PAGE_EXECUTE_WRITECOPY
}


def parse_pattern(text: str) -> Tuple[bytes, bytes]:
    """Return (values, masks); masks bit=1 means compare that nibble."""
    values: List[int] = []
    masks: List[int] = []
    for tok in text.split():
        if tok in ("?", "??"):
            values.append(0)
            masks.append(0)
            continue
        if len(tok) != 2:
            raise ValueError(f"bad pattern token: {tok!r} (expected 2 hex chars or ??)")
        val = 0
        mask = 0
        for weight, ch in ((16, tok[0]), (1, tok[1])):
            if ch == "?":
                continue
            try:
                v = int(ch, 16)
            except ValueError:
                raise ValueError(f"bad pattern token: {tok!r}") from None
            val |= v * weight
            mask |= 0xF * weight
        values.append(val)
        masks.append(mask)
    if not values:
        raise ValueError("empty pattern")
    return bytes(values), bytes(masks)


def scan_bytes(data: bytes, pat: bytes, mask: bytes) -> List[int]:
    """Return every start offset where the pattern matches (overlapping matches included)."""
    if not pat or len(data) < len(pat):
        return []
    m = len(pat)
    hits: List[int] = []
    # Anchor on the first fully specified byte if there is one; this makes long scans much faster.
    anchor = next((i for i, x in enumerate(mask) if x == 0xFF), None)
    i = 0
    n = len(data)
    while i <= n - m:
        if anchor is not None:
            pos = data.find(pat[anchor : anchor + 1], i + anchor)
            if pos < 0:
                break
            i = pos - anchor
            if i > n - m:
                break
        ok = True
        for j in range(m):
            if (data[i + j] & mask[j]) != (pat[j] & mask[j]):
                ok = False
                break
        if ok:
            hits.append(i)
        i += 1
    return hits


# --------------------------------------------------------------------------- PE helpers
def parse_pe(data: bytes) -> Optional[Dict]:
    if len(data) < 0x40 or data[:2] != b"MZ":
        return None
    e_lfanew = struct.unpack_from("<I", data, 0x3C)[0]
    if e_lfanew + 24 > len(data) or data[e_lfanew : e_lfanew + 4] != b"PE\0\0":
        return None
    coff = e_lfanew + 4
    machine, num_sections, timestamp, _, _, opt_size, _ = struct.unpack_from("<HHIIIHH", data, coff)
    opt = coff + 20
    if opt + opt_size > len(data) or opt_size < 64:
        return None
    magic = struct.unpack_from("<H", data, opt)[0]
    if magic == 0x20B:
        image_base = struct.unpack_from("<Q", data, opt + 24)[0]
    elif magic == 0x10B:
        image_base = struct.unpack_from("<I", data, opt + 28)[0]
    else:
        return None
    size_of_image = struct.unpack_from("<I", data, opt + 56)[0]
    size_of_headers = struct.unpack_from("<I", data, opt + 60)[0]
    sections = []
    sec = opt + opt_size
    for i in range(num_sections):
        off = sec + i * 40
        if off + 40 > len(data):
            break
        name = data[off : off + 8].split(b"\0", 1)[0].decode("ascii", "replace")
        vsize, vaddr, raw_size, raw_ptr = struct.unpack_from("<IIII", data, off + 8)
        sections.append({"name": name, "vsize": vsize, "vaddr": vaddr,
                         "raw_size": raw_size, "raw_ptr": raw_ptr})
    return {"machine": machine, "timestamp": timestamp, "image_base": image_base,
            "size_of_image": size_of_image, "size_of_headers": size_of_headers,
            "sections": sections}


def file_off_to_rva(pe: Optional[Dict], file_off: int) -> int:
    if pe:
        for s in pe["sections"]:
            if s["raw_ptr"] <= file_off < s["raw_ptr"] + s["raw_size"]:
                return s["vaddr"] + (file_off - s["raw_ptr"])
    return file_off


def resolve_rip32_buffer(buf: bytes, hit: int, disp_offset: int, instr_len: int) -> Optional[int]:
    if hit < 0 or hit + disp_offset + 4 > len(buf):
        return None
    disp = struct.unpack_from("<i", buf, hit + disp_offset)[0]
    return hit + instr_len + disp


# --------------------------------------------------------------------------- live process (Windows x64)
class MEMORY_BASIC_INFORMATION64(ctypes.Structure):
    _fields_ = [
        ("BaseAddress", ctypes.c_ulonglong),
        ("AllocationBase", ctypes.c_ulonglong),
        ("AllocationProtect", wintypes.DWORD),
        ("__alignment1", wintypes.DWORD),
        ("RegionSize", ctypes.c_ulonglong),
        ("State", wintypes.DWORD),
        ("Protect", wintypes.DWORD),
        ("Type", wintypes.DWORD),
        ("__alignment2", wintypes.DWORD),
    ]


class MODULEENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("th32ModuleID", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("GlblcntUsage", wintypes.DWORD),
        ("ProccntUsage", wintypes.DWORD),
        ("modBaseAddr", ctypes.c_void_p),
        ("modBaseSize", wintypes.DWORD),
        ("hModule", wintypes.HMODULE),
        ("szModule", wintypes.WCHAR * 256),
        ("szExePath", wintypes.WCHAR * 260),
    ]


def _kernel32():
    if sys.platform != "win32":
        raise RuntimeError("live process scanning requires Windows")
    if ctypes.sizeof(ctypes.c_void_p) != 8:
        raise RuntimeError("use 64-bit Python for x64 live process scanning")
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k.OpenProcess.restype = wintypes.HANDLE
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    k.ReadProcessMemory.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
                                    ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
    k.ReadProcessMemory.restype = wintypes.BOOL
    k.VirtualQueryEx.argtypes = [wintypes.HANDLE, ctypes.c_void_p,
                                 ctypes.POINTER(MEMORY_BASIC_INFORMATION64), ctypes.c_size_t]
    k.VirtualQueryEx.restype = ctypes.c_size_t
    k.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k.Module32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MODULEENTRY32W)]
    k.Module32FirstW.restype = wintypes.BOOL
    k.Module32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MODULEENTRY32W)]
    k.Module32NextW.restype = wintypes.BOOL
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    return k


def _open_for_read(k, pid: int):
    h = k.OpenProcess(0x0410, False, pid)  # PROCESS_QUERY_INFORMATION | PROCESS_VM_READ
    if not h:
        raise OSError(ctypes.get_last_error(), f"OpenProcess({pid}) failed")
    return h


def enum_modules(pid: int) -> List[Dict]:
    k = _kernel32()
    TH32CS_SNAPMODULE, TH32CS_SNAPMODULE32 = 0x8, 0x10
    snap = k.CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, pid)
    if snap == wintypes.HANDLE(-1).value:
        raise OSError(ctypes.get_last_error(), "CreateToolhelp32Snapshot failed")
    out: List[Dict] = []
    try:
        me = MODULEENTRY32W()
        me.dwSize = ctypes.sizeof(me)
        if k.Module32FirstW(snap, ctypes.byref(me)):
            while True:
                out.append({"name": me.szModule, "base": int(me.modBaseAddr or 0),
                            "size": int(me.modBaseSize), "path": me.szExePath})
                if not k.Module32NextW(snap, ctypes.byref(me)):
                    break
    finally:
        k.CloseHandle(snap)
    return out


def _read_process(k, h, addr: int, size: int) -> Optional[bytes]:
    buf = ctypes.create_string_buffer(size)
    got = ctypes.c_size_t(0)
    if not k.ReadProcessMemory(h, ctypes.c_void_p(addr), buf, size, ctypes.byref(got)):
        return None
    if got.value != size:
        return None
    return buf.raw


def scan_process(pid: int, pat: bytes, mask: bytes, module: Optional[str] = None,
                 base: Optional[int] = None, size: Optional[int] = None) -> List[int]:
    k = _kernel32()
    start, end = 0x10000, 0x00007FFFFFFEFFFF
    if module:
        matches = [m for m in enum_modules(pid) if m["name"].lower() == module.lower()]
        if not matches:
            raise ValueError(f"module {module!r} not found in pid {pid}")
        base, size = matches[0]["base"], matches[0]["size"]
    if base is not None and size:
        start, end = base, base + size
    h = _open_for_read(k, pid)
    hits: List[int] = []
    chunk = 4 * 1024 * 1024
    try:
        addr = start
        while addr < end:
            mbi = MEMORY_BASIC_INFORMATION64()
            got = k.VirtualQueryEx(h, ctypes.c_void_p(addr), ctypes.byref(mbi), ctypes.sizeof(mbi))
            if not got:
                break
            rstart = int(mbi.BaseAddress or 0)
            rend = rstart + int(mbi.RegionSize)
            if rend <= addr:
                break
            protect = int(mbi.Protect)
            readable = (int(mbi.State) == 0x1000 and (protect & 0x100) == 0 and
                        (protect & 0xFF) in READABLE_PROTECT)
            if readable:
                s, e = max(rstart, addr), min(rend, end)
                off = s
                while off < e:
                    to_read = min(chunk + len(pat) - 1, e - off)
                    data = _read_process(k, h, off, to_read)
                    if data:
                        for rel in scan_bytes(data, pat, mask):
                            hits.append(off + rel)
                    off += chunk
            addr = rend
    finally:
        k.CloseHandle(h)
    return hits


# --------------------------------------------------------------------------- self-test
def _make_test_pe() -> bytes:
    """Tiny valid-enough PE32+ with one .text section at RVA 0x1000, raw 0x200."""
    e_lfanew = 0x80
    buf = bytearray(0x400)
    buf[0:2] = b"MZ"
    struct.pack_into("<I", buf, 0x3C, e_lfanew)
    buf[e_lfanew : e_lfanew + 4] = b"PE\0\0"
    coff = e_lfanew + 4
    opt_size = 0xF0
    struct.pack_into("<HHIIIHH", buf, coff, 0x8664, 1, 0x65A1B2C3, 0, 0, opt_size, 0x22)
    opt = coff + 20
    struct.pack_into("<H", buf, opt, 0x20B)
    struct.pack_into("<Q", buf, opt + 24, 0x140000000)
    struct.pack_into("<I", buf, opt + 56, 0x3000)
    struct.pack_into("<I", buf, opt + 60, 0x200)
    sec = opt + opt_size
    buf[sec : sec + 8] = b".text\0\0\0"
    struct.pack_into("<IIII", buf, sec + 8, 0x100, 0x1000, 0x200, 0x200)
    return bytes(buf)


def self_test() -> int:
    ok = True

    def check(name: str, cond: bool, detail: str = "") -> None:
        nonlocal ok
        print(("PASS " if cond else "FAIL ") + name + (f" ({detail})" if detail and not cond else ""))
        ok = ok and cond

    pat_hex = "48 8B 05 ?? ?? ?? ?? 48 85 C0"
    pat, mask = parse_pattern(pat_hex)
    body = bytes.fromhex("48 8B 05 11 22 33 44 48 85 C0")
    data = b"\x90" * 0x20 + body + b"\xCC" * 8 + body + b"\x00"
    hits = scan_bytes(data, pat, mask)
    check("wildcard pattern finds two hits", hits == [0x20, 0x20 + len(body) + 8], repr(hits))

    pat2, mask2 = parse_pattern("4? 8B")
    check("nibble wildcard matches 0x48/0x4F but not 0x58",
          scan_bytes(bytes([0x48, 0x8B, 0x4F, 0x8B, 0x58, 0x8B]), pat2, mask2) == [0, 2])

    try:
        parse_pattern("zz")
        bad = False
    except ValueError:
        bad = True
    check("invalid pattern rejected", bad)

    buf = bytes.fromhex("00000000488B0510000000")  # instruction at offset 4: disp=0x10
    target = resolve_rip32_buffer(buf, 4, 3, 7)
    check("RIP32 resolution", target == 4 + 7 + 0x10, repr(target))

    pe = parse_pe(_make_test_pe())
    check("PE header parsed", pe is not None and pe["image_base"] == 0x140000000 and pe["timestamp"] == 0x65A1B2C3)
    check("PE section RVA mapping", pe is not None and file_off_to_rva(pe, 0x200) == 0x1000)
    check("PE VA mapping", pe is not None and pe["image_base"] + file_off_to_rva(pe, 0x210) == 0x140001010)

    raw_hits = scan_bytes(b"\x90" + body, pat, mask)
    check("self-test body scan", raw_hits == [1])

    print("SELF-TEST " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 4


# --------------------------------------------------------------------------- CLI
def _print_results(results: List[Dict], as_json: bool) -> None:
    if as_json:
        print(json.dumps(results, indent=2, ensure_ascii=False))
        return
    for i, r in enumerate(results):
        bits = [f"[{i}]"]
        for key in ("file_offset", "rva", "va", "disp", "target_rva", "target_va"):
            if r.get(key) is not None:
                bits.append(f"{key}=0x{r[key]:X}" if isinstance(r[key], int) else f"{key}={r[key]}")
        print(" ".join(bits))
    print(f"total={len(results)} unique={len(results) == 1}")


def main(argv: Optional[Sequence[str]] = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_mutually_exclusive_group()
    src.add_argument("--file", type=Path, help="scan a binary file (PE file offsets/RVAs)")
    src.add_argument("--pid", type=int, help="scan a live Windows x64 process")
    src.add_argument("--self-test", action="store_true", help="run built-in tests")
    ap.add_argument("--pattern", help="IDA-style byte pattern")
    ap.add_argument("--module", help="live: restrict to module name (e.g. TARGET.exe)")
    ap.add_argument("--base", type=lambda s: int(s, 0), help="live: restrict to base address")
    ap.add_argument("--size", type=lambda s: int(s, 0), help="live: restrict to size")
    ap.add_argument("--list-modules", action="store_true", help="live: list modules for --pid and exit")
    ap.add_argument("--rip32", action="store_true", help="resolve RIP-relative disp for each hit")
    ap.add_argument("--disp-offset", type=int, default=3)
    ap.add_argument("--instr-len", type=int, default=7)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    if args.self_test:
        return self_test()
    if args.list_modules:
        if args.pid is None:
            ap.error("--list-modules requires --pid")
        mods = enum_modules(args.pid)
        for m in mods:
            print(f"0x{m['base']:016X} 0x{m['size']:08X} {m['name']}  {m['path']}")
        return 0
    if args.pid is not None and not args.pattern:
        ap.error("--pattern is required with --pid")
    if not args.pattern or (not args.file and args.pid is None):
        ap.error("choose --file or --pid, and provide --pattern")
    try:
        pat, mask = parse_pattern(args.pattern)
        if args.file:
            data = args.file.read_bytes()
            pe = parse_pe(data)
            offsets = scan_bytes(data, pat, mask)
            results: List[Dict] = []
            for off in offsets:
                r: Dict = {"file_offset": off, "rva": file_off_to_rva(pe, off)}
                if pe:
                    r["va"] = pe["image_base"] + r["rva"]
                if args.rip32:
                    r["disp"] = struct.unpack_from("<i", data, off + args.disp_offset)[0]
                    next_rva = file_off_to_rva(pe, off + args.instr_len)
                    trva = next_rva + r["disp"]
                    r["target_rva"] = trva
                    if pe:
                        r["target_va"] = pe["image_base"] + trva
                results.append(r)
            _print_results(results, args.json)
            return 0 if results else 2
        else:
            hits = scan_process(args.pid, pat, mask, args.module, args.base, args.size)
            results = []
            if args.rip32 or args.json:
                k = _kernel32()
                h = _open_for_read(k, args.pid)
                try:
                    for hva in hits:
                        r = {"va": hva}
                        if args.rip32:
                            raw = _read_process(k, h, hva + args.disp_offset, 4)
                            if raw is not None:
                                disp = struct.unpack("<i", raw)[0]
                                r["disp"] = disp
                                r["target_va"] = hva + args.instr_len + disp
                        results.append(r)
                finally:
                    k.CloseHandle(h)
            else:
                results = [{"va": h} for h in hits]
            _print_results(results, args.json)
            return 0 if results else 2
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
