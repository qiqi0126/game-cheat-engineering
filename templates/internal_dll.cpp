// internal_dll.cpp — DX11 Present hook + ImGui menu skeleton (internal DLL)
// Dependencies: Dear ImGui (core + imgui_impl_win32 + imgui_impl_dx11), MinHook, d3d11.lib, dxgi.lib.
// Build as x64 Release DLL /MT. See templates/README.md.
// Insert: toggle menu. END (or the Unload button): remove hooks and FreeLibrary.
// This is a UI/lifecycle skeleton; integrate your Resolver/Entity/Feature modules in DrawCheatUi().

#include <windows.h>
#include <d3d11.h>
#include <dxgi.h>
#include <MinHook.h>
#include "imgui.h"
#include "imgui_impl_win32.h"
#include "imgui_impl_dx11.h"

#include <atomic>
#include <cstdio>

extern IMGUI_IMPL_API LRESULT ImGui_ImplWin32_WndProcHandler(HWND hWnd, UINT msg, WPARAM wParam, LPARAM lParam);

namespace {

HMODULE g_module = nullptr;
std::atomic<bool> g_running{true};
std::atomic<bool> g_menuOpen{false};
std::atomic<bool> g_imguiReady{false};
std::atomic<bool> g_imguiCreated{false};
std::atomic<bool> g_renderDisabled{false};
std::atomic<bool> g_inPresent{false};

ID3D11Device* g_dev = nullptr;
ID3D11DeviceContext* g_ctx = nullptr;
ID3D11RenderTargetView* g_rtv = nullptr;
IDXGISwapChain* g_sc = nullptr;
HWND g_hwnd = nullptr;
WNDPROC g_origWndProc = nullptr;

using PresentFn = HRESULT(WINAPI*)(IDXGISwapChain*, UINT, UINT);
using ResizeFn = HRESULT(WINAPI*)(IDXGISwapChain*, UINT, UINT, UINT, DXGI_FORMAT, UINT);
PresentFn g_origPresent = nullptr;
ResizeFn g_origResize = nullptr;
LPVOID g_presentTarget = nullptr;
LPVOID g_resizeTarget = nullptr;
bool g_hooksCreated = false;

void CleanupRtv() {
    if (g_rtv) { g_rtv->Release(); g_rtv = nullptr; }
}

bool CreateRtv(IDXGISwapChain* sc) {
    ID3D11Texture2D* backbuffer = nullptr;
    if (FAILED(sc->GetBuffer(0, IID_PPV_ARGS(&backbuffer))) || !backbuffer) return false;
    HRESULT hr = g_dev->CreateRenderTargetView(backbuffer, nullptr, &g_rtv);
    backbuffer->Release();
    return SUCCEEDED(hr);
}

void DrawCheatUi() {
    // Replace with your snapshot-driven UI. Keep it allocation-light in the render path.
    ImGui::SetNextWindowSize(ImVec2(360, 240), ImGuiCond_FirstUseEver);
    ImGui::Begin("Render Service");
    ImGui::TextUnformatted("Insert: show/hide | END: unload");
    ImGui::Separator();
    static bool esp = true;
    static bool aim = false;
    static float fovPx = 64.0f;
    static float smooth = 0.35f;
    ImGui::Checkbox("ESP (placeholder)", &esp);
    ImGui::Checkbox("Aimbot hold (placeholder)", &aim);
    ImGui::SliderFloat("FOV px", &fovPx, 10.0f, 240.0f, "%.0f");
    ImGui::SliderFloat("Smooth", &smooth, 0.0f, 1.0f, "%.2f");
    ImGui::Separator();
    if (ImGui::Button("Unload")) g_running = false;
    ImGui::End();
}

LRESULT CALLBACK hkWndProc(HWND hwnd, UINT msg, WPARAM wparam, LPARAM lparam) {
    if (g_menuOpen.load() && ImGui::GetCurrentContext() &&
        ImGui_ImplWin32_WndProcHandler(hwnd, msg, wparam, lparam)) return TRUE;
    return g_origWndProc ? CallWindowProcW(g_origWndProc, hwnd, msg, wparam, lparam)
                         : DefWindowProcW(hwnd, msg, wparam, lparam);
}

void InitImGui(IDXGISwapChain* sc) {
    DXGI_SWAP_CHAIN_DESC desc{};
    if (FAILED(sc->GetDesc(&desc)) || !desc.OutputWindow) return;
    g_hwnd = desc.OutputWindow;

    if (!g_dev) {
        if (FAILED(sc->GetDevice(IID_PPV_ARGS(&g_dev))) || !g_dev) return;
        g_dev->GetImmediateContext(&g_ctx);
    }
    if (!g_rtv && !CreateRtv(sc)) return;
    g_sc = sc;

    if (!g_origWndProc) {
        g_origWndProc = reinterpret_cast<WNDPROC>(
            SetWindowLongPtrW(g_hwnd, GWLP_WNDPROC, reinterpret_cast<LONG_PTR>(hkWndProc)));
    }

    IMGUI_CHECKVERSION();
    ImGui::CreateContext();
    ImGuiIO& io = ImGui::GetIO();
    io.IniFilename = nullptr;                 // do not write imgui.ini beside the game
    io.LogFilename = nullptr;
    io.ConfigFlags |= ImGuiConfigFlags_NavEnableKeyboard;
    io.ConfigFlags &= ~ImGuiConfigFlags_ViewportsEnable;
    ImGui::StyleColorsDark();
    ImGui_ImplWin32_Init(g_hwnd);

    // Add the CJK font BEFORE DX11 backend init so the font atlas is uploaded with it.
    if (GetFileAttributesW(L"C:\\Windows\\Fonts\\msyh.ttc") != INVALID_FILE_ATTRIBUTES) {
        ImFontConfig cfg{};
        cfg.OversampleH = 2;
        cfg.OversampleV = 2;
        io.Fonts->AddFontFromFileTTF("C:\\Windows\\Fonts\\msyh.ttc", 18.0f, &cfg, io.Fonts->GetGlyphRangesChineseFull());
    } else {
        io.Fonts->AddFontDefault();
    }

    if (!ImGui_ImplDX11_Init(g_dev, g_ctx)) {
        ImGui_ImplWin32_Shutdown();
        ImGui::DestroyContext();
        return;
    }
    g_imguiCreated = true;
    g_imguiReady = true;
}

HRESULT WINAPI hkPresent(IDXGISwapChain* sc, UINT sync, UINT flags) {
    if (g_inPresent.exchange(true)) return g_origPresent(sc, sync, flags);
    if (g_running.load() && !g_renderDisabled.load()) {
        __try {
            if (!g_imguiReady.load()) InitImGui(sc);
            if (g_imguiReady.load() && g_menuOpen.load()) {
                ImGuiIO& io = ImGui::GetIO();
                io.MouseDrawCursor = true;
                ImGui_ImplDX11_NewFrame();
                ImGui_ImplWin32_NewFrame();
                ImGui::NewFrame();
                DrawCheatUi();
                ImGui::Render();
                if (g_ctx && g_rtv) {
                    g_ctx->OMSetRenderTargets(1, &g_rtv, nullptr);
                    ImGui_ImplDX11_RenderDrawData(ImGui::GetDrawData());
                }
            }
        } __except (EXCEPTION_EXECUTE_HANDLER) {
            // Never let UI failures take down the game process; stop drawing for this session.
            g_renderDisabled = true;
            g_imguiReady = false;
        }
    }
    g_inPresent = false;
    return g_origPresent(sc, sync, flags);
}

HRESULT WINAPI hkResize(IDXGISwapChain* sc, UINT bc, UINT w, UINT h, DXGI_FORMAT fmt, UINT fl) {
    if (g_imguiReady.load()) ImGui_ImplDX11_InvalidateDeviceObjects();
    CleanupRtv();
    HRESULT hr = g_origResize(sc, bc, w, h, fmt, fl);
    if (SUCCEEDED(hr) && g_imguiReady.load() && g_dev) {
        if (CreateRtv(sc)) ImGui_ImplDX11_CreateDeviceObjects();
    }
    return hr;
}

bool InitHooks() {
    WNDCLASSEXW wc{sizeof(wc)};
    wc.lpfnWndProc = DefWindowProcW;
    wc.hInstance = GetModuleHandleW(nullptr);
    wc.lpszClassName = L"GckDummySwapchainWindow";
    RegisterClassExW(&wc);
    HWND wnd = CreateWindowExW(0, wc.lpszClassName, L"", WS_OVERLAPPEDWINDOW, 0, 0, 64, 64,
                               nullptr, nullptr, wc.hInstance, nullptr);
    if (!wnd) return false;

    DXGI_SWAP_CHAIN_DESC sd{};
    sd.BufferCount = 1;
    sd.BufferDesc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
    sd.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT;
    sd.OutputWindow = wnd;
    sd.SampleDesc.Count = 1;
    sd.Windowed = TRUE;
    sd.SwapEffect = DXGI_SWAP_EFFECT_DISCARD;

    IDXGISwapChain* sc = nullptr;
    ID3D11Device* dev = nullptr;
    ID3D11DeviceContext* ctx = nullptr;
    D3D_FEATURE_LEVEL fl{};
    HRESULT hr = D3D11CreateDeviceAndSwapChain(nullptr, D3D_DRIVER_TYPE_HARDWARE, nullptr, 0,
                                               nullptr, 0, D3D11_SDK_VERSION, &sd, &sc, &dev, &fl, &ctx);
    bool ok = false;
    if (SUCCEEDED(hr) && sc) {
        void** vt = *reinterpret_cast<void***>(sc);
        g_origPresent = reinterpret_cast<PresentFn>(vt[8]);   // IDXGISwapChain::Present
        g_origResize = reinterpret_cast<ResizeFn>(vt[13]);   // IDXGISwapChain::ResizeBuffers
        if (g_origPresent && g_origResize && MH_Initialize() == MH_OK) {
            g_presentTarget = reinterpret_cast<LPVOID>(vt[8]);
            g_resizeTarget = reinterpret_cast<LPVOID>(vt[13]);
            MH_STATUS s1 = MH_CreateHook(g_presentTarget,
                                         reinterpret_cast<LPVOID>(&hkPresent),
                                         reinterpret_cast<LPVOID*>(&g_origPresent));
            MH_STATUS s2 = MH_CreateHook(g_resizeTarget,
                                         reinterpret_cast<LPVOID>(&hkResize),
                                         reinterpret_cast<LPVOID*>(&g_origResize));
            if (s1 == MH_OK && s2 == MH_OK && MH_EnableHook(MH_ALL_HOOKS) == MH_OK) {
                g_hooksCreated = true;
                ok = true;
            } else {
                MH_DisableHook(MH_ALL_HOOKS);
                if (s1 == MH_OK) MH_RemoveHook(g_presentTarget);
                if (s2 == MH_OK) MH_RemoveHook(g_resizeTarget);
                MH_Uninitialize();
            }
        }
    }
    if (ctx) ctx->Release();
    if (dev) dev->Release();
    if (sc) sc->Release();
    DestroyWindow(wnd);
    UnregisterClassW(wc.lpszClassName, wc.hInstance);
    return ok;
}

void Shutdown() {
    g_running = false;
    if (g_hwnd && g_origWndProc) {
        SetWindowLongPtrW(g_hwnd, GWLP_WNDPROC, reinterpret_cast<LONG_PTR>(g_origWndProc));
        g_origWndProc = nullptr;
    }
    if (g_hooksCreated) {
        MH_DisableHook(MH_ALL_HOOKS);
        if (g_presentTarget) MH_RemoveHook(g_presentTarget);
        if (g_resizeTarget) MH_RemoveHook(g_resizeTarget);
        MH_Uninitialize();
        g_presentTarget = g_resizeTarget = nullptr;
        g_hooksCreated = false;
    }
    Sleep(150);  // let any in-flight Present/Resize call return before freeing the image

    if (g_imguiCreated.exchange(false)) {
        ImGui_ImplDX11_Shutdown();
        ImGui_ImplWin32_Shutdown();
        ImGui::DestroyContext();
    }
    g_imguiReady = false;
    CleanupRtv();
    if (g_ctx) { g_ctx->Release(); g_ctx = nullptr; }
    if (g_dev) { g_dev->Release(); g_dev = nullptr; }
    g_sc = nullptr;
}

DWORD WINAPI Worker(LPVOID) {
    if (!InitHooks()) {
        // No hook: unload quietly. A production build should log to an in-memory ring buffer.
        FreeLibraryAndExitThread(g_module, 0);
        return 0;
    }
    bool prevInsert = false;
    while (g_running.load()) {
        const bool insertDown = (GetAsyncKeyState(VK_INSERT) & 0x8000) != 0;
        if (insertDown && !prevInsert) g_menuOpen = !g_menuOpen.load();
        prevInsert = insertDown;
        if (GetAsyncKeyState(VK_END) & 0x8000) { g_running = false; break; }
        Sleep(16);
    }
    Shutdown();
    FreeLibraryAndExitThread(g_module, 0);
    return 0;
}

}  // namespace

BOOL APIENTRY DllMain(HMODULE mod, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        g_module = mod;
        DisableThreadLibraryCalls(mod);
        HANDLE th = CreateThread(nullptr, 0, Worker, nullptr, 0, nullptr);
        if (th) CloseHandle(th);
    }
    return TRUE;
}
