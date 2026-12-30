// external_core.hpp — external process read/write + pattern scan core (Windows x64, C++20)
// Template only: replace placeholders and add target-specific resolver/entity logic in your project.
#pragma once

#include <windows.h>
#include <cstdint>
#include <optional>
#include <string>
#include <vector>

namespace gck {

struct ModuleInfo {
    uintptr_t base = 0;
    size_t size = 0;
};

class Process {
public:
    Process() = default;
    ~Process() { Close(); }
    Process(const Process&) = delete;
    Process& operator=(const Process&) = delete;

    // exeName: e.g. L"TARGET_GAME.exe" (case-insensitive)
    bool Open(const std::wstring& exeName, bool write = false);
    bool OpenByPid(DWORD pid, bool write = false);
    void Close();

    bool IsOpen() const { return handle_ != nullptr; }
    DWORD pid() const { return pid_; }

    bool Read(uintptr_t addr, void* out, size_t n) const;
    bool Write(uintptr_t addr, const void* in, size_t n) const;
    template <class T> bool Read(uintptr_t addr, T& out) const { return Read(addr, &out, sizeof(T)); }
    template <class T> bool Write(uintptr_t addr, const T& v) const { return Write(addr, &v, sizeof(T)); }
    uintptr_t ReadPtr(uintptr_t addr) const;

    std::optional<ModuleInfo> GetModule(const std::wstring& name) const;
    std::optional<ModuleInfo> GetMainModule() const;

private:
    HANDLE handle_ = nullptr;
    DWORD pid_ = 0;
};

struct Pattern {
    std::vector<uint8_t> bytes;
    std::vector<uint8_t> masks;  // 0xFF exact, 0x00 wildcard, nibble masks supported (e.g. 4?)
};

// Format: "48 8B 05 ?? ?? ?? ?? 48 85 C0" or "48 8B 05 ? ? ? ? 48 85 C0"
std::optional<Pattern> ParsePattern(const std::string& text);

// Returns absolute virtual addresses in the target process. If range is set, scans only that module range.
std::vector<uintptr_t> ScanProcess(const Process& p, const Pattern& pat,
                                   std::optional<ModuleInfo> range = std::nullopt);

// For a matched instruction (e.g. mov reg,[rip+disp32]) computes hit + instrLen + *(int32_t*)(hit + dispOffset).
uintptr_t ResolveRip32(const Process& p, uintptr_t hit, int dispOffset, int instrLen);

}  // namespace gck
