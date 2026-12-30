#!/usr/bin/env python3
"""validate_skill.py — structural + self-test validation for the game-cheat-engineering skill."""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import List

ROOT = Path(__file__).resolve().parent.parent
NAME = "game-cheat-engineering"


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    checks: List[dict] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append({"name": name, "ok": bool(ok), "detail": detail})
        print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail and not ok else ""))

    skill_md = ROOT / "SKILL.md"
    check("SKILL.md exists", skill_md.is_file())
    text = skill_md.read_text(encoding="utf-8") if skill_md.is_file() else ""
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.S)
    check("SKILL.md has YAML frontmatter", m is not None)
    fm = {}
    if m:
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                fm[k.strip()] = v.strip().strip('"').strip("'")
    check("frontmatter name == game-cheat-engineering", fm.get("name") == NAME, repr(fm.get("name")))
    desc = fm.get("description", "")
    check("description is discoverable (length + trigger words)",
          len(desc) >= 60 and all(w in desc for w in ("外挂", "透视", "自瞄", "防封", "偏移")),
          f"len={len(desc)}")
    check("SKILL.md is substantial", len(text) >= 8000, f"len={len(text)}")

    # Every backticked or linked path under references/, templates/, scripts/ must exist.
    refs = set(re.findall(r"`((?:references|templates|scripts)/[^`\s]+)`", text))
    refs |= set(re.findall(r"\]\(((?:references|templates|scripts)/[^)\s#]+)", text))
    missing = sorted(p for p in refs if not (ROOT / p).exists())
    check("all SKILL.md resource paths exist", not missing, ", ".join(missing) or f"checked {len(refs)} paths")

    ref_dir = ROOT / "references"
    refs_found = sorted(ref_dir.glob("*.md")) if ref_dir.is_dir() else []
    check("at least 8 reference chapters", len(refs_found) >= 8, f"found {len(refs_found)}")
    for f in refs_found:
        body = f.read_text(encoding="utf-8")
        check(f"reference {f.name} non-empty + headed", len(body) >= 1200 and body.lstrip().startswith("#"), f"{len(body)} bytes")

    templates = ROOT / "templates"
    needed = ["CMakeLists.txt", "external_core.hpp", "external_core.cpp", "external_overlay.cpp",
              "internal_dll.cpp", "kernel_driver.c", "config.json", "offsets.example.json",
              "frida_il2cpp.js", "README.md"]
    for n in needed:
        f = templates / n
        check(f"template {n} exists", f.is_file() and f.stat().st_size > 100)

    for jf in ("config.json", "offsets.example.json"):
        p = templates / jf
        try:
            json.loads(p.read_text(encoding="utf-8"))
            good = True
            detail = ""
        except Exception as exc:  # noqa: BLE001
            good, detail = False, str(exc)
        check(f"JSON valid: {jf}", good, detail)

    for pf in sorted((ROOT / "scripts").glob("*.py")):
        try:
            compile(pf.read_text(encoding="utf-8"), str(pf), "exec")
            good, detail = True, ""
        except SyntaxError as exc:
            good, detail = False, str(exc)
        check(f"Python syntax: {pf.name}", good, detail)

    tokens = {
        "internal_dll.cpp": ["IDXGISwapChain", "hkPresent", "MH_RemoveHook", "ImGui_ImplDX11"],
        "kernel_driver.c": ["DriverEntry", "MmCopyVirtualMemory", "IoCreateDevice", "__except"],
        "external_overlay.cpp": ["WS_EX_LAYERED", "WS_EX_TRANSPARENT", "SetLayeredWindowAttributes"],
        "frida_il2cpp.js": ["Interceptor.attach", "Il2CppArray", "readPtrArray"],
    }
    for fn, toks in tokens.items():
        body = (templates / fn).read_text(encoding="utf-8")
        missing_toks = [t for t in toks if t not in body]
        check(f"template sanity: {fn}", not missing_toks, ", ".join(missing_toks))

    node = shutil.which("node")
    if node:
        r = subprocess.run([node, "--check", str(templates / "frida_il2cpp.js")],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        check("frida_il2cpp.js JS syntax (node --check)", r.returncode == 0, (r.stderr or "").strip()[:300])

    for script in ("cheat_math.py", "pattern_scan.py", "aim_sim.py"):
        r = subprocess.run([sys.executable, str(ROOT / "scripts" / script), "--self-test"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        last = (r.stdout.strip().splitlines() or [""])[-1]
        check(f"self-test: {script}", r.returncode == 0 and "PASS" in r.stdout, f"rc={r.returncode}; {last}; {r.stderr.strip()[:200]}")

    all_files = [p for p in ROOT.rglob("*") if p.is_file() and "__pycache__" not in p.parts and ".git" not in p.parts]
    total_lines = 0
    for p in all_files:
        try:
            total_lines += len(p.read_text(encoding="utf-8", errors="ignore").splitlines())
        except OSError:
            pass
    check("deliverable has all component groups", (ROOT / "references").is_dir() and (ROOT / "templates").is_dir() and (ROOT / "scripts").is_dir())

    failed = [c for c in checks if not c["ok"]]
    print(f"\nfiles={len(all_files)} lines={total_lines} checks={len(checks)} failed={len(failed)}")
    if failed:
        print("FAILED: " + "; ".join(c["name"] for c in failed))
        print("SKILL VALIDATION FAILED")
        return 1
    print("SKILL VALIDATION PASSED")
    if args.json:
        print(json.dumps({"ok": True, "files": len(all_files), "lines": total_lines, "checks": checks}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
