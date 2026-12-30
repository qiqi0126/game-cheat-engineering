// external_overlay.cpp — standalone transparent overlay skeleton (GDI + color key)
// Build with MSVC/CMake. Run: external_overlay.exe [TARGET_GAME.exe]
// Shows animated demo boxes when the target is not running; hold END to quit.
// Production ESP: replace DrawDemo() with snapshot -> W2S -> draw calls; do NOT read game memory here.

#include <windows.h>
#include <cmath>
#include <cstdio>
#include <string>
#include <vector>
#include "external_core.hpp"

#ifndef DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2
#define DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 ((DPI_AWARENESS_CONTEXT)-4)
#endif

namespace {

constexpr COLORREF kKeyColor = RGB(1, 0, 1);  // never use near-black for real ESP colors
constexpr wchar_t kClassName[] = L"RenderServiceOverlay";
constexpr wchar_t kWindowTitle[] = L"RenderService";

struct AppState {
    HWND overlay = nullptr;
    HWND target = nullptr;
    gck::Process proc;
    int width = 0;
    int height = 0;
};

BOOL CALLBACK EnumProc(HWND hwnd, LPARAM lp) {
    struct Ctx { DWORD pid; HWND best; }* c = reinterpret_cast<Ctx*>(lp);
    DWORD pid = 0;
    GetWindowThreadProcessId(hwnd, &pid);
    if (pid != c->pid || !IsWindowVisible(hwnd) || GetWindow(hwnd, GW_OWNER) != nullptr) return TRUE;
    RECT rc{};
    if (GetClientRect(hwnd, &rc) && rc.right - rc.left > 200 && rc.bottom - rc.top > 150) {
        c->best = hwnd;
        return FALSE;
    }
    return TRUE;
}

HWND FindGameWindow(DWORD pid) {
    struct Ctx { DWORD pid; HWND best; } c{pid, nullptr};
    EnumWindows(EnumProc, reinterpret_cast<LPARAM>(&c));
    return c.best;
}

bool ClientRectOnScreen(HWND hwnd, RECT& out) {
    RECT rc{};
    if (!hwnd || !IsWindow(hwnd) || IsIconic(hwnd) || !GetClientRect(hwnd, &rc)) return false;
    POINT tl{rc.left, rc.top}, br{rc.right, rc.bottom};
    ClientToScreen(hwnd, &tl);
    ClientToScreen(hwnd, &br);
    out = {tl.x, tl.y, br.x, br.y};
    return (out.right - out.left) > 0 && (out.bottom - out.top) > 0;
}

void DrawDemo(HDC dc, int w, int h, ULONGLONG now) {
    HBRUSH key = CreateSolidBrush(kKeyColor);
    RECT all{0, 0, w, h};
    FillRect(dc, &all, key);
    DeleteObject(key);

    SetBkMode(dc, TRANSPARENT);
    SetTextColor(dc, RGB(235, 235, 235));
    HFONT font = CreateFontW(-16, 0, 0, 0, FW_NORMAL, FALSE, FALSE, FALSE,
                             DEFAULT_CHARSET, OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS,
                             CLEARTYPE_QUALITY, DEFAULT_PITCH | FF_SWISS, L"Segoe UI");
    HGDIOBJ oldFont = SelectObject(dc, font);
    const wchar_t* tip = L"RenderService overlay self-test  |  hold END to quit";
    TextOutW(dc, 24, 24, tip, static_cast<int>(wcslen(tip)));

    const float t = static_cast<float>(now % 100000) / 1000.0f;
    const float scale = static_cast<float>(h) / 1080.0f;
    for (int i = 0; i < 3; ++i) {
        float cx = 0.30f * w + 0.20f * w * i + std::sin(t * 0.7f + i) * 0.04f * w;
        float boxH = (250.0f - i * 25.0f) * scale;
        float boxW = boxH * (i == 0 ? 0.42f : 0.50f);
        float top = 0.42f * h + std::cos(t * 0.9f + i * 1.7f) * 30.0f * scale;
        RECT box{static_cast<LONG>(cx - boxW / 2), static_cast<LONG>(top),
                 static_cast<LONG>(cx + boxW / 2), static_cast<LONG>(top + boxH)};

        HPEN pen = CreatePen(PS_SOLID, (i == 1 ? 1 : 2), i == 1 ? RGB(80, 220, 255) : RGB(255, 90, 70));
        HGDIOBJ oldPen = SelectObject(dc, pen);
        HGDIOBJ oldBrush = SelectObject(dc, GetStockObject(NULL_BRUSH));
        Rectangle(dc, box.left, box.top, box.right, box.bottom);

        // health bar
        float hp = 0.85f - 0.25f * i + 0.08f * std::sin(t + i);
        int barX = box.left - 8;
        RECT barBg{barX, box.top, barX + 4, box.bottom};
        HBRUSH bg = CreateSolidBrush(RGB(20, 20, 20));
        FillRect(dc, &barBg, bg);
        DeleteObject(bg);
        RECT barFg{barX, box.bottom - static_cast<int>((box.bottom - box.top) * hp), barX + 4, box.bottom};
        HBRUSH fg = CreateSolidBrush(i == 1 ? RGB(80, 220, 255) : RGB(255, 90, 70));
        FillRect(dc, &barFg, fg);
        DeleteObject(fg);

        SelectObject(dc, oldBrush);
        SelectObject(dc, oldPen);
        DeleteObject(pen);

        wchar_t label[64]{};
        swprintf_s(label, L"DEMO %d   %dm", i + 1, 35 + i * 28);
        TextOutW(dc, box.left, box.top - 22, label, static_cast<int>(wcslen(label)));
    }

    // crosshair
    HPEN cross = CreatePen(PS_SOLID, 1, RGB(0, 255, 0));
    HGDIOBJ old = SelectObject(dc, cross);
    MoveToEx(dc, w / 2 - 8, h / 2, nullptr);
    LineTo(dc, w / 2 + 8, h / 2);
    MoveToEx(dc, w / 2, h / 2 - 8, nullptr);
    LineTo(dc, w / 2, h / 2 + 8);
    SelectObject(dc, old);
    DeleteObject(cross);

    SelectObject(dc, oldFont);
    DeleteObject(font);
}

void RenderFrame(AppState& st) {
    RECT rc{};
    HWND target = st.proc.IsOpen() ? FindGameWindow(st.proc.pid()) : nullptr;
    st.target = target;
    if (!ClientRectOnScreen(target, rc)) {
        // Fallback: primary monitor (for demo/self-test). In production hide the overlay when the game
        // is minimized or not foreground, or follow the target client area only.
        rc = {0, 0, GetSystemMetrics(SM_CXSCREEN), GetSystemMetrics(SM_CYSCREEN)};
    }
    const int w = rc.right - rc.left;
    const int h = rc.bottom - rc.top;
    if (w <= 0 || h <= 0) return;

    RECT cur{};
    GetWindowRect(st.overlay, &cur);
    if (cur.left != rc.left || cur.top != rc.top || cur.right != rc.right || cur.bottom != rc.bottom) {
        SetWindowPos(st.overlay, HWND_TOPMOST, rc.left, rc.top, w, h, SWP_NOACTIVATE | SWP_SHOWWINDOW);
    }
    st.width = w;
    st.height = h;

    HDC wndDc = GetDC(st.overlay);
    HDC memDc = CreateCompatibleDC(wndDc);
    BITMAPINFO bmi{};
    bmi.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
    bmi.bmiHeader.biWidth = w;
    bmi.bmiHeader.biHeight = -h;  // top-down
    bmi.bmiHeader.biPlanes = 1;
    bmi.bmiHeader.biBitCount = 32;
    bmi.bmiHeader.biCompression = BI_RGB;
    void* bits = nullptr;
    HBITMAP bmp = CreateDIBSection(wndDc, &bmi, DIB_RGB_COLORS, &bits, nullptr, 0);
    HGDIOBJ oldBmp = SelectObject(memDc, bmp);

    DrawDemo(memDc, w, h, GetTickCount64());
    BitBlt(wndDc, 0, 0, w, h, memDc, 0, 0, SRCCOPY);

    SelectObject(memDc, oldBmp);
    DeleteObject(bmp);
    DeleteDC(memDc);
    ReleaseDC(st.overlay, wndDc);
}

LRESULT CALLBACK WndProc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
    if (msg == WM_DESTROY) { PostQuitMessage(0); return 0; }
    return DefWindowProcW(hwnd, msg, wp, lp);
}

}  // namespace

int main(int argc, char** argv) {
    SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);

    std::wstring targetName = L"TARGET_GAME.exe";
    if (argc >= 2) {
        int n = MultiByteToWideChar(CP_UTF8, 0, argv[1], -1, nullptr, 0);
        if (n > 0) {
            targetName.resize(static_cast<size_t>(n - 1));
            MultiByteToWideChar(CP_UTF8, 0, argv[1], -1, targetName.data(), n);
        }
    }

    AppState st;
    if (st.proc.Open(targetName, false)) {
        auto mod = st.proc.GetMainModule();
        std::wprintf(L"[+] target %ls pid=%lu base=%p size=0x%zx\n", targetName.c_str(), st.proc.pid(),
                     mod ? reinterpret_cast<void*>(mod->base) : nullptr, mod ? mod->size : 0);
    } else {
        std::wprintf(L"[!] %ls not running (or access denied). Demo overlay only.\n", targetName.c_str());
    }

    WNDCLASSEXW wc{};
    wc.cbSize = sizeof(wc);
    wc.lpfnWndProc = WndProc;
    wc.hInstance = GetModuleHandleW(nullptr);
    wc.lpszClassName = kClassName;
    wc.hCursor = LoadCursorW(nullptr, IDC_ARROW);
    if (!RegisterClassExW(&wc)) { std::printf("RegisterClassExW failed: %lu\n", GetLastError()); return 1; }

    st.overlay = CreateWindowExW(
        WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
        kClassName, kWindowTitle, WS_POPUP, 0, 0, 1280, 720, nullptr, nullptr, wc.hInstance, nullptr);
    if (!st.overlay) { std::printf("CreateWindowExW failed: %lu\n", GetLastError()); return 1; }
    SetLayeredWindowAttributes(st.overlay, kKeyColor, 0, LWA_COLORKEY);
    SetWindowDisplayAffinity(st.overlay, WDA_EXCLUDEFROMCAPTURE);  // best-effort; ignore failure
    ShowWindow(st.overlay, SW_SHOWNOACTIVATE);

    bool running = true;
    while (running) {
        MSG msg{};
        while (PeekMessageW(&msg, nullptr, 0, 0, PM_REMOVE)) {
            if (msg.message == WM_QUIT) { running = false; break; }
            TranslateMessage(&msg);
            DispatchMessageW(&msg);
        }
        if (GetAsyncKeyState(VK_END) & 0x8000) running = false;  // hold END to quit (demo only)
        if (running) RenderFrame(st);
        Sleep(16);
    }

    if (IsWindow(st.overlay)) DestroyWindow(st.overlay);
    UnregisterClassW(kClassName, wc.hInstance);
    return 0;
}
