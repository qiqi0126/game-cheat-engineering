// external_core.cpp — implementation for external_core.hpp
#include "external_core.hpp"

#include <tlhelp32.h>
#include <algorithm>
#include <cstring>
#include <cwchar>

namespace gck {
namespace {

bool IsReadableProtect(DWORD protect) {
    if (protect & (PAGE_GUARD | PAGE_NOACCESS)) return false;
    switch (protect & 0xFF) {
        case PAGE_READONLY:
        case PAGE_READWRITE:
        case PAGE_WRITECOPY:
        case PAGE_EXECUTE_READ:
        case PAGE_EXECUTE_READWRITE:
        case PAGE_EXECUTE_WRITECOPY:
            return true;
        default:
            return false;
    }
}

bool MatchAt(const uint8_t* data, const Pattern& pat) {
    for (size_t j = 0; j < pat.bytes.size(); ++j) {
        if ((data[j] & pat.masks[j]) != (pat.bytes[j] & pat.masks[j])) return false;
    }
    return true;
}

void ScanBuffer(const uint8_t* data, size_t size, uintptr_t base, const Pattern& pat,
                std::vector<uintptr_t>& out) {
    if (size < pat.bytes.size()) return;
    const size_t last = size - pat.bytes.size();
    for (size_t i = 0; i <= last; ++i) {
        if (MatchAt(data + i, pat)) out.push_back(base + i);
    }
}

}  // namespace

bool Process::Open(const std::wstring& exeName, bool write) {
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
    if (snap == INVALID_HANDLE_VALUE) return false;
    PROCESSENTRY32W pe{};
    pe.dwSize = sizeof(pe);
    DWORD found = 0;
    if (Process32FirstW(snap, &pe)) {
        do {
            if (_wcsicmp(pe.szExeFile, exeName.c_str()) == 0) { found = pe.th32ProcessID; break; }
        } while (Process32NextW(snap, &pe));
    }
    CloseHandle(snap);
    return found && OpenByPid(found, write);
}

bool Process::OpenByPid(DWORD pid, bool write) {
    Close();
    DWORD access = PROCESS_VM_READ | PROCESS_QUERY_INFORMATION;
    if (write) access |= PROCESS_VM_WRITE | PROCESS_VM_OPERATION;
    HANDLE h = OpenProcess(access, FALSE, pid);
    if (!h) return false;
    handle_ = h;
    pid_ = pid;
    return true;
}

void Process::Close() {
    if (handle_) CloseHandle(handle_);
    handle_ = nullptr;
    pid_ = 0;
}

bool Process::Read(uintptr_t addr, void* out, size_t n) const {
    if (!handle_ || !out || n == 0 || addr < 0x10000) return false;
    SIZE_T got = 0;
    return ReadProcessMemory(handle_, reinterpret_cast<LPCVOID>(addr), out, n, &got) && got == n;
}

bool Process::Write(uintptr_t addr, const void* in, size_t n) const {
    if (!handle_ || !in || n == 0 || addr < 0x10000) return false;
    SIZE_T put = 0;
    return WriteProcessMemory(handle_, reinterpret_cast<LPVOID>(addr), in, n, &put) && put == n;
}

uintptr_t Process::ReadPtr(uintptr_t addr) const {
    uintptr_t v = 0;
    return Read(addr, v) ? v : 0;
}

std::optional<ModuleInfo> Process::GetModule(const std::wstring& name) const {
    if (!handle_) return std::nullopt;
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, pid_);
    if (snap == INVALID_HANDLE_VALUE) return std::nullopt;
    MODULEENTRY32W me{};
    me.dwSize = sizeof(me);
    std::optional<ModuleInfo> result;
    if (Module32FirstW(snap, &me)) {
        do {
            if (_wcsicmp(me.szModule, name.c_str()) == 0) {
                result = ModuleInfo{reinterpret_cast<uintptr_t>(me.modBaseAddr), me.modBaseSize};
                break;
            }
        } while (Module32NextW(snap, &me));
    }
    CloseHandle(snap);
    return result;
}

std::optional<ModuleInfo> Process::GetMainModule() const {
    if (!handle_) return std::nullopt;
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, pid_);
    if (snap == INVALID_HANDLE_VALUE) return std::nullopt;
    MODULEENTRY32W me{};
    me.dwSize = sizeof(me);
    std::optional<ModuleInfo> result;
    if (Module32FirstW(snap, &me)) {
        result = ModuleInfo{reinterpret_cast<uintptr_t>(me.modBaseAddr), me.modBaseSize};
    }
    CloseHandle(snap);
    return result;
}

std::optional<Pattern> ParsePattern(const std::string& text) {
    Pattern p;
    size_t i = 0;
    while (i < text.size()) {
        while (i < text.size() && (text[i] == ' ' || text[i] == '\t' || text[i] == '\n')) ++i;
        if (i >= text.size()) break;
        size_t start = i;
        while (i < text.size() && text[i] != ' ' && text[i] != '\t' && text[i] != '\n') ++i;
        std::string tok = text.substr(start, i - start);
        if (tok == "?" || tok == "??") {
            p.bytes.push_back(0);
            p.masks.push_back(0);
            continue;
        }
        if (tok.size() != 2) return std::nullopt;
        auto hex = [](char c) -> int {
            if (c >= '0' && c <= '9') return c - '0';
            if (c >= 'a' && c <= 'f') return c - 'a' + 10;
            if (c >= 'A' && c <= 'F') return c - 'A' + 10;
            return -1;
        };
        int hi = (tok[0] == '?') ? -2 : hex(tok[0]);
        int lo = (tok[1] == '?') ? -2 : hex(tok[1]);
        if (hi == -1 || lo == -1) return std::nullopt;
        uint8_t val = 0, mask = 0;
        if (hi >= 0) { val |= static_cast<uint8_t>(hi << 4); mask |= 0xF0; }
        if (lo >= 0) { val |= static_cast<uint8_t>(lo); mask |= 0x0F; }
        p.bytes.push_back(val);
        p.masks.push_back(mask);
    }
    if (p.bytes.empty()) return std::nullopt;
    return p;
}

std::vector<uintptr_t> ScanProcess(const Process& p, const Pattern& pat,
                                   std::optional<ModuleInfo> range) {
    std::vector<uintptr_t> hits;
    if (!p.IsOpen() || pat.bytes.empty()) return hits;

    uintptr_t addr = range ? range->base : 0x10000;
    const uintptr_t hardEnd = range ? range->base + range->size : 0x00007FFFFFFEFFFFULL;
    const size_t plen = pat.bytes.size();
    const size_t chunk = 4 * 1024 * 1024;
    std::vector<uint8_t> buf(chunk + plen - 1);

    HANDLE query = OpenProcess(PROCESS_QUERY_INFORMATION, FALSE, p.pid());
    if (!query) return hits;

    while (addr < hardEnd) {
        MEMORY_BASIC_INFORMATION mbi{};
        if (VirtualQueryEx(query, reinterpret_cast<LPCVOID>(addr), &mbi, sizeof(mbi)) == 0) {
            break;
        }
        uintptr_t regionStart = reinterpret_cast<uintptr_t>(mbi.BaseAddress);
        uintptr_t regionEnd = regionStart + mbi.RegionSize;
        uintptr_t next = regionEnd;
        if (regionEnd <= addr) break;

        if (mbi.State == MEM_COMMIT && IsReadableProtect(mbi.Protect)) {
            uintptr_t start = std::max(regionStart, addr);
            uintptr_t end = std::min(regionEnd, hardEnd);
            if (start < end) {
                for (uintptr_t off = start; off < end; off += chunk) {
                    size_t toRead = static_cast<size_t>(std::min<uintptr_t>(chunk + plen - 1, end - off));
                    if (p.Read(off, buf.data(), toRead)) {
                        ScanBuffer(buf.data(), toRead, off, pat, hits);
                    }
                }
            }
        }
        if (next <= addr) break;
        addr = next;
    }
    CloseHandle(query);
    return hits;
}

uintptr_t ResolveRip32(const Process& p, uintptr_t hit, int dispOffset, int instrLen) {
    int32_t disp = 0;
    if (!p.Read(hit + static_cast<uintptr_t>(dispOffset), disp)) return 0;
    return static_cast<uintptr_t>(static_cast<int64_t>(hit) + instrLen + disp);
}

}  // namespace gck
