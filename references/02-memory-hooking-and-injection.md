# 02 内存读写、注入、Hook 与 Overlay

目标：把“能读能画”做对。默认先做**外部读写 + 独立 Overlay**，需要内部调用/强隐蔽时再切**内部 DLL + Present Hook** 或 **内核驱动/DMA**。

---

## 1. 外部进程读写核心

### 1.1 打开进程与句柄权限

```cpp
HANDLE OpenGame(DWORD pid, bool write) {
    DWORD access = PROCESS_VM_READ | PROCESS_QUERY_INFORMATION | PROCESS_VM_OPERATION;
    if (write) access |= PROCESS_VM_WRITE;
    return OpenProcess(access, FALSE, pid);   // 不要 PROCESS_ALL_ACCESS
}
```

- 受保护进程（PPL/反作弊内核回调）会直接拒绝；此时 `OpenProcess` 失败不是代码问题，换驱动/DMA/内部方案。
- 外部每帧 `ReadProcessMemory` 是最显眼的模式之一；驱动读写见参考 05。
- 降低句柄暴露：只有在需要时打开、用最小权限；更彻底是驱动/DMA（不创建游戏句柄）。
- `NtReadVirtualMemory`/`NtWriteVirtualMemory` 与 `ReadProcessMemory` 语义类似，最终都走内核；不要以为换 API 就隐身。

### 1.2 模块基址

```cpp
uintptr_t GetModuleBase(DWORD pid, const std::wstring& module) {
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, pid);
    if (snap == INVALID_HANDLE_VALUE) return 0;
    MODULEENTRY32W me{ sizeof(me) };
    uintptr_t base = 0;
    if (Module32FirstW(snap, &me)) {
        do {
            if (_wcsicmp(me.szModule, module.c_str()) == 0) { base = (uintptr_t)me.modBaseAddr; break; }
        } while (Module32NextW(snap, &me));
    }
    CloseHandle(snap);
    return base;
}
```

PEB 遍历（x64，仅作了解/内部自定位）：

```
gs:[0x60] → PEB
PEB + 0x18 → PEB_LDR_DATA*
Ldr + 0x20 → InMemoryOrderModuleList（LIST_ENTRY）
+0x10 → LDR_DATA_TABLE_ENTRY 的 InMemoryOrderLinks
入口 + 0x30 → DllBase；+0x40 → SizeOfImage；+0x58 → BaseDllName(UNICODE_STRING)
```

### 1.3 安全读写模板

```cpp
struct Memory {
    HANDLE h = nullptr;
    template <class T>
    bool Read(uintptr_t addr, T& out) const {
        if (!h || addr < 0x10000) return false;
        SIZE_T got = 0;
        return ReadProcessMemory(h, (LPCVOID)addr, &out, sizeof(T), &got) && got == sizeof(T);
    }
    bool ReadBuf(uintptr_t addr, void* out, size_t n) const {
        SIZE_T got = 0;
        return n && ReadProcessMemory(h, (LPCVOID)addr, out, n, &got) && got == n;
    }
    template <class T>
    bool Write(uintptr_t addr, const T& v) const {
        SIZE_T put = 0;
        return h && WriteProcessMemory(h, (LPVOID)addr, &v, sizeof(T), &put) && put == sizeof(T);
    }
};
```

- 读指针：`uintptr_t p; if (!mem.Read(addr, p)) return;` 再校验 `p` 的范围与对齐。
- 跨页读可能只成功一部分：`ReadProcessMemory` 失败时 `got` 可能非 0；关键结构必须整块成功再用。
- 不要用 `IsBadReadPtr` 做校验（已废弃、race 不安全、会吞异常）；用状态码 + 结构化校验。

### 1.4 特征码扫描

给 `scripts/pattern_scan.py` 传入模块基址（或 dump 文件）与 pattern。核心算法：

```cpp
struct Pattern { std::vector<uint8_t> bytes; std::vector<uint8_t> mask; }; // mask: 1 精确, 0 通配

std::vector<uintptr_t> Scan(const uint8_t* data, size_t size, const Pattern& pat) {
    std::vector<uintptr_t> hits;
    if (pat.bytes.empty() || size < pat.bytes.size()) return hits;
    const size_t last = size - pat.bytes.size();
    for (size_t i = 0; i <= last; ++i) {
        size_t j = 0;
        for (; j < pat.bytes.size(); ++j)
            if (pat.mask[j] && data[i + j] != pat.bytes[j]) break;
        if (j == pat.bytes.size()) hits.push_back(i);
    }
    return hits;
}
```

- 只在模块的可读节（`.text`/`.rdata`/`.data`）扫描；优先 `.text`，跨节 pattern 要按虚拟地址连续读取或逐节拼接。
- 必须检查 `hits.size() == 1`；否则报错而不是取第一个。
- 模式串格式：`48 8B 05 ?? ?? ?? ?? 48 85 C0`；也支持 IDA 的 `?` 单通配；半字节掩码（如 `4?`）要额外实现。
- 解析 RIP 相对：找到 `mov reg, [rip+disp32]` 的 opcode 位置后，按指令长度算 `next = hit + instr_len`，`target = next + disp`；`instr_len` 因指令而异，不要固定为 7，除非 pattern 确实是 `48 8B 05` 这类固定长度。
- 解析 `lea reg, [rip+disp32]` 同理，disp 偏移通常 3，指令长度 7。
- 扫描结果地址在 x64 上是“模块内偏移或绝对 VA”；offset DB 里存 pattern，不存绝对 VA。

### 1.5 偏移解析器接口

```cpp
struct Field { uintptr_t off; bool valid; };
class Resolver {
public:
    bool Init(HANDLE process, uintptr_t base, const BuildProfile& profile);
    template <class T> bool ReadField(uintptr_t obj, Field f, T& out) const {
        return f.valid && mem.Read(obj + f.off, out);
    }
    Field Get(const char* name) const;   // 未解析/失败 → {0,false}
private:
    Memory mem; uintptr_t base = 0;
};
```

解析失败时**不要**返回 0 偏移继续读写 `obj+0`；字段带 `valid`，功能层先 `if (!f.valid) return;`。

---

## 2. 外部 Overlay（推荐起步）

### 2.1 窗口属性

```cpp
HWND overlay = CreateWindowExW(
    WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
    L"CheatOverlayClass", L"Overlay", WS_POPUP,
    0, 0, 1920, 1080, nullptr, nullptr, hInstance, nullptr);
```

- `WS_EX_LAYERED | WS_EX_TRANSPARENT`：鼠标穿透。
- `WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE`：不进任务栏、不抢焦点。
- `SetWindowDisplayAffinity(overlay, WDA_EXCLUDEFROMCAPTURE)`：降低被普通截图/DXGI 捕获的概率（Win10 2004+；AC 自己的内核截图不受此限制）。
- 用 `SetWindowLongPtrW` 或 `ShowWindow(overlay, SW_SHOWNOACTIVATE)`；不要 `SetForegroundWindow`。
- 高 DPI：进程启动时 `SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2)`；Overlay 尺寸用游戏客户区物理像素。

### 2.2 对齐游戏客户区

```cpp
struct Rect { int x, y, w, h; };
Rect GameClientRect(HWND game) {
    RECT rc; GetClientRect(game, &rc);
    POINT tl{ rc.left, rc.top }, br{ rc.right, rc.bottom };
    ClientToScreen(game, &tl); ClientToScreen(game, &br);
    return { tl.x, tl.y, rc.right - rc.left, rc.bottom - rc.top };
}
```

- 每 100–250ms 或窗口消息触发时重算；`MoveWindow(overlay, rc.x, rc.y, rc.w, rc.h, FALSE)`。
- 游戏最小化（`IsIconic`）或不在前台时 `ShowWindow(overlay, SW_HIDE)`；恢复时 `SW_SHOWNOACTIVATE`。
- 独占全屏下独立 Overlay 通常盖不住；提示改为无边框窗口，或在内部 Hook Present 绘制。
- 多显示器/负坐标：`MoveWindow` 用屏幕坐标即可，注意 `SetProcessDpiAwarenessContext` 避免 DPI 虚拟化。

### 2.3 绘制方式

| 方式 | 优点 | 缺点 / 风险 |
|---|---|---|
| GDI 双缓冲 + 颜色键（`SetLayeredWindowAttributes(RGB(1,0,1), 0, LWA_COLORKEY)`） | 零依赖、几行代码可跑 | 硬边缘、抗锯齿差、颜色键冲突；大规模绘制性能一般 |
| Direct2D + DirectComposition / `UpdateLayeredWindow` per-pixel alpha | 现代、平滑、透明 | 代码复杂；仍是独立窗口可被枚举 |
| D3D11 透明 swapchain（`DXGI_ALPHA_MODE_PREMULTIPLIED` + DirectComposition） | GPU 加速、可接 ImGui | 初始化复杂；不同 GPU 驱动差异 |
| 内部 Hook Present + ImGui | 与游戏帧同步、全屏可用 | 进入游戏进程，检测面最大 |

模板 `templates/external_overlay.cpp` 给的是颜色键版本，适合第一阶段打通 ESP；正式发布建议换 D3D11/D2D 合成。

**绘制数据流**：采集线程写 `FrameSnapshot`（双缓冲）→ Overlay 线程取最新快照 → 按 `w,h` 运行 W2S → 建绘制列表（线/框/条/文字）→ 一次绘制。绝不在绘制线程里读游戏内存。

### 2.4 文本与 DPI

- GDI 字体创建一次缓存；中文字体 `Microsoft YaHei`；每帧 `SetBkMode(TRANSPARENT)`。
- 字号随分辨率缩放：`scale = screenH / 1080.0f`，最小 11px；DPI 缩放已由 per-monitor aware 处理，不要重复乘。
- 离屏文本用 `DrawTextW` + `DT_NOCLIP | DT_SINGLELINE`；检查矩形宽度，超长截断。

---

## 3. 内部 DLL 与 Present Hook

### 3.1 入口规范

```cpp
BOOL APIENTRY DllMain(HMODULE mod, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(mod);
        g_module = mod;
        HANDLE th = CreateThread(nullptr, 0, [](LPVOID) -> DWORD {
            CheatMain();
            return 0;
        }, nullptr, 0, nullptr);
        if (th) CloseHandle(th);
    }
    return TRUE;
}
```

- `DllMain` 里不做渲染、不装载 ImGui、不等待线程；`CheatMain` 自己判游戏窗口是否就绪。
- 退出用 `FreeLibraryAndExitThread(g_module, 0)`，不要在主线程 `FreeLibrary` 自己导致死锁。

### 3.2 Present Hook 初始化（D3D11）

```cpp
typedef HRESULT(WINAPI* PresentFn)(IDXGISwapChain*, UINT, UINT);
typedef HRESULT(WINAPI* ResizeFn)(IDXGISwapChain*, UINT, UINT, UINT, DXGI_FORMAT, UINT);
PresentFn g_present = nullptr;
ResizeFn  g_resize  = nullptr;

bool InitPresentHook() {
    WNDCLASSEXW wc{ sizeof(wc) }; wc.lpfnWndProc = DefWindowProcW;
    wc.hInstance = GetModuleHandleW(nullptr); wc.lpszClassName = L"DummyWnd";
    RegisterClassExW(&wc);
    HWND wnd = CreateWindowExW(0, L"DummyWnd", L"", WS_OVERLAPPEDWINDOW, 0,0,64,64, nullptr,nullptr,wc.hInstance,nullptr);

    DXGI_SWAP_CHAIN_DESC sd{};
    sd.BufferCount = 1; sd.BufferDesc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
    sd.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT;
    sd.OutputWindow = wnd; sd.SampleDesc.Count = 1; sd.Windowed = TRUE;
    sd.SwapEffect = DXGI_SWAP_EFFECT_DISCARD;

    IDXGISwapChain* sc = nullptr;
    ID3D11Device* dev = nullptr; ID3D11DeviceContext* ctx = nullptr;
    D3D_FEATURE_LEVEL fl{};
    if (FAILED(D3D11CreateDeviceAndSwapChain(nullptr, D3D_DRIVER_TYPE_HARDWARE, nullptr, 0,
        nullptr, 0, D3D11_SDK_VERSION, &sd, &sc, &dev, &fl, &ctx))) return false;

    void** vt = *(void***)sc;
    g_present = (PresentFn)vt[8];     // IDXGISwapChain::Present
    g_resize  = (ResizeFn)vt[13];     // IDXGISwapChain::ResizeBuffers

    MH_Initialize();
    MH_CreateHook((LPVOID)vt[8],  &hkPresent, (LPVOID*)&g_present);
    MH_CreateHook((LPVOID)vt[13], &hkResize,  (LPVOID*)&g_resize);
    MH_EnableHook(MH_ALL_HOOKS);      // 会短暂挂起线程，只在初始化时做一次

    ctx->Release(); dev->Release(); sc->Release();
    DestroyWindow(wnd); UnregisterClassW(wc.lpszClassName, wc.hInstance);
    return true;
}
```

版本索引核对：`IDXGISwapChain` 继承 `IDXGIObject→IUnknown` 后，`Present` 是第 8 个槽（0-based），`ResizeBuffers` 是第 13 个；D3D12 的 swapchain 同为 `IDXGISwapChain3`，索引相同；D3D9 是 `IDirect3DDevice9::EndScene` 索引 42（vtable 方法数依 DirectX 版本核对）。不要盲信索引，用调试器看 vtable 指向 `dxgi!Present` 验证。

### 3.3 Present 回调骨架

```cpp
HRESULT WINAPI hkPresent(IDXGISwapChain* sc, UINT sync, UINT flags) {
    static bool in_hook = false;
    if (in_hook) return g_present(sc, sync, flags);
    in_hook = true;
    __try {
        if (!g_imgui_ready) InitImGui(sc);        // 从 swapchain 取 device/context
        if (g_imgui_ready && g_menu_open) {
            ImGui_ImplDX11_NewFrame();
            ImGui_ImplWin32_NewFrame();
            ImGui::NewFrame();
            DrawMenuAndEsp();                      // 只读快照，不读游戏内存
            ImGui::Render();
            ID3D11DeviceContext* ctx = nullptr; sc->GetDevice(__uuidof(ID3D11Device), (void**)&g_dev);
            g_dev->GetImmediateContext(&ctx);
            ID3D11RenderTargetView* rtv = nullptr;
            sc->GetBuffer(0, __uuidof(ID3D11Texture2D), (void**)&g_backbuffer);
            g_dev->CreateRenderTargetView(g_backbuffer, nullptr, &rtv);
            ctx->OMSetRenderTargets(1, &rtv, nullptr);
            ImGui_ImplDX11_RenderDrawData(ImGui::GetDrawData());
            rtv->Release(); ctx->Release(); g_dev->Release();
        }
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        g_imgui_ready = false;                     // 出错就停画，不拖垮游戏
    }
    in_hook = false;
    return g_present(sc, sync, flags);
}
```

实际工程应缓存 `g_dev/g_ctx/g_rtv`，只在 `ResizeBuffers` 前释放、之后重建（见模板 `templates/internal_dll.cpp`）。上面的每帧 `GetDevice/GetBuffer/CreateRTV` 仅为展示资源来源，不可用于正式版。

- `ResizeBuffers` 回调：先 `ImGui_ImplDX11_InvalidateDeviceObjects()`，释放 RTV，调用原函数，重建 RTV，再 `CreateDeviceObjects()`。
- ImGui 配置：`io.ConfigFlags &= ~ImGuiConfigFlags_ViewportsEnable;`（禁多视口，避免额外窗口/钩子）；字体用 `AddFontFromFileTTF` 从内存或系统字体加载，检查返回非空。
- 屏幕尺寸：`ImGui::GetIO().DisplaySize` 就是当前渲染分辨率；GDI 覆盖层则用客户区矩形。
- 输入：推荐 `SetWindowLongPtrW(gameHwnd, GWLP_WNDPROC, ...)` 仅转发 `WM_KEYDOWN/WM_KEYUP/WM_MOUSEMOVE/WM_LBUTTONDOWN/WM_LBUTTONUP/WM_MOUSEWHEEL`；或直接轮询 `GetAsyncKeyState` 做菜单键，菜单交互用 ImGui 自带后端需要 WndProc。卸载时恢复 `SetWindowLongPtrW`，并保证转调原 WndProc（包括 `ImGui_ImplWin32_WndProcHandler` 返回 true 时不要传给它）。
- 退出：`g_running=false` → 等渲染线程退出 → `ImGui_ImplDX11_Shutdown`、`ImGui_ImplWin32_Shutdown`、`ImGui::DestroyContext` → `MH_DisableHook(MH_ALL_HOOKS)`、`MH_RemoveHook`、`MH_Uninitialize` → `FreeLibraryAndExitThread`。
- **不要**在 Present 里 `Sleep`/等待锁/写文件/分配大对象；这些会造成卡顿并放大时序检测特征。

### 3.4 Hook 技术对比

| 技术 | 原理 | 稳定性 | 被发现面 | 适用 |
|---|---|---|---|---|
| IAT Hook | 改导入表函数指针 | 高 | IAT 完整性、模块内存扫描 | 旧程序/自研；游戏很少用 |
| Inline Hook (MinHook/Detours) | 改函数入口 5–14 字节跳转 | 中高（需 trampoline） | `.text` 校验、反汇编扫描、trampoline 内存 | Present、渲染、内部函数 |
| 虚表指针替换 | 改对象 vtable 槽 | 高（单对象） | 对象内存扫描、vtable 校验 | swapchain、相机、本地玩家对象 |
| EAT Hook | 改导出表 | 中 | 导出表校验 | 少用 |
| VEH + 硬件断点 | 异常处理器接住 debug 寄存器 | 中 | DR 寄存器、VEH 链、异常频率 | 反调试/少量断点 |
| 线程劫持 | 改线程 RIP 跳入 shellcode | 低 | 线程上下文、起始地址 | 临时执行/注入 |
| 驱动回调 | 内核通知/过滤 | 高 | 驱动本身 | 内核级（见参考 05） |

**选择原则**：能不 Hook 就不 Hook；能换对象虚表就不改 `.text`；必须改 `.text` 时避开反作弊频繁校验的模块（`ntdll`/`kernel32`/游戏核心循环），并确保可完整恢复。

### 3.5 手动映射（Manual Map）流程

`LoadLibrary` 注入会留下合法模块记录，但也会被模块枚举/黑名单/签名检查发现。手动映射可去掉“已加载模块”的显式记录，但内存页仍是私有提交，别把它当隐身。

1. 在目标进程分配内存（优先靠近镜像 PreferredBase ±2GB，便于 32 位重定位）。
2. 复制 PE 头与各节；按 `VirtualProtect` 设置节权限（`.text` RX、`.rdata` R、`.data` RW）。
3. 处理基址重定位：`IMAGE_DIRECTORY_ENTRY_BASERELOC`，x64 主要 `IMAGE_REL_BASED_DIR64`；若加载在首选基址可跳过。
4. 解析导入表：`LoadLibraryA`/`GetProcAddress`；不要依赖目标进程已有的同名模块版本。
5. 处理 TLS：`IMAGE_DIRECTORY_ENTRY_TLS`，分配 TLS 索引并调用回调（或至少让 DllMain 的 TLS 使用不出错）。
6. 擦除 PE 头（可选，降低静态扫描命中；不防 VAD 检查）。
7. 调用入口 `DllMain(DLL_PROCESS_ATTACH)`；内部再创建线程或挂 Hook。
8. 需要 PEB 摘链时：遍历 `PEB->Ldr` 的 `InLoadOrderModuleList`/`InMemoryOrderModuleList`/`InMemoryOrderModuleList`，把该模块的 `LIST_ENTRY` 双向摘除；自己保存映射基址与 SizeOfImage，后续不能依赖 `GetModuleHandle`。摘链只影响依赖 PEB 的枚举，`NtQueryVirtualMemory`/工作集扫描仍能看到私有可执行页。

> 现成映射器（kdmapper、HHook 等）可作研究参考；每条都要核对目标系统版本、签名与蓝屏风险。生产交付至少提供自写 loader 或明确版本适配。

### 3.6 注入方式对比

| 方式 | 实现 | 痕迹 | 建议 |
|---|---|---|---|
| `CreateRemoteThread` + `LoadLibrary` | 最经典 | 模块列表新增、远程线程、启动地址在 kernel32 | 仅离线/调试 |
| `NtCreateThreadEx` + `LoadLibrary` | 同上，绕过部分用户态 API Hook | 内核仍可见线程/模块 | 比 CRT 略隐蔽，仍非生产级 |
| `QueueUserAPC` / `NtQueueApcThread` | 借已有线程执行 | 线程/模块记录 | 适合短时执行或引导 |
| 线程劫持 | `SuspendThread`+改 RIP | 上下文异常、易崩 | 不推荐做长期驻留 |
| 手动映射 | 自建映像 | 无 PEB 模块记录，但有私有可执行页、线程起点可能异常 | 内部 DLL 常见起步 |
| 模块踩踏/合法模块代理 | 用合法签名模块空间/伪装模块 | 需篡改合法模块，完整性校验风险 | 高对抗环境研究 |
| 驱动映射 | 内核把驱动映射进内核 | 驱动列表/回调/签名校验 | 见参考 05 |
| 输入注入/硬件 | DMA、KVM、外部设备 | 主机侧少 | 强 AC 路线 |

---

## 4. 内部 Overlay 的另一种选择：对象虚表替换

```cpp
// 以 swapchain 为例：不改 dxgi 代码，只改对象 vtable 槽（需确认 vtable 所在页可写或临时 VirtualProtect）
void** vt = *(void***)swapchain;
DWORD old;
VirtualProtect(&vt[8], sizeof(void*), PAGE_READWRITE, &old);
g_origPresent = (PresentFn)vt[8];
vt[8] = (void*)&hkPresent;
VirtualProtect(&vt[8], sizeof(void*), old, &old);
```

- 只影响该 swapchain 对象（如果对象不是共享 vtable 实例则更局部）；有些游戏/AC 会校验 swapchain 对象内存或 vtable 指针，仍有被发现风险。
- 卸载时恢复 `vt[8] = g_origPresent`。
- 渲染 API 换 D3D12/Vulkan 时，思路一样：找 `IDXGISwapChain::Present` / `vkQueuePresentKHR` 的对象或函数。

---

## 5. Linux / Proton 速记

- 读进程：`process_vm_readv(pid, ...)`、`/proc/<pid>/mem`（需权限/ptrace_scope 配置）、`ptrace(PTRACE_PEEKDATA)`。
- 写进程：`process_vm_writev`；`ptrace` 改寄存器/内存。
- 模块基址：读 `/proc/<pid>/maps`，按 ELF 节偏移计算。
- 图形 Overlay：LD_PRELOAD 拦截 Vulkan `vkQueuePresentKHR`/`vkCreateSwapchainKHR` 或 OpenGL `eglSwapBuffers`；Vulkan 层也可注入，但更容易被游戏完整性校验。
- 反作弊：EAC/BE 在 Linux 上支持部分游戏（通过内核模块/用户态），不要照搬 Windows 结论；先看 `/proc/modules`、`lsmod`、进程树与 AC 日志。
- Steam Deck 上开发调试可用 `gdb`/`frida`；上线前去掉调试痕迹。

---

## 6. 构建依赖清单（C++）

- 编译器：MSVC 2022（v143），C++20，x64 Release。
- 第三方：MinHook（或 Detours）、Dear ImGui（docking 可不用；必须有 `imgui_impl_win32.cpp`、`imgui_impl_dx11.cpp`）、DirectX 11 SDK（Windows SDK 自带）。
- 链接：`d3d11.lib dxgi.lib user32.lib gdi32.lib psapi.lib`；MinHook 静态库。
- 若用静态 CRT：`/MT`；不需要异常跨 DLL 边界。

参考 `templates/CMakeLists.txt` 与 `templates/internal_dll.cpp`。

---

## 7. 本阶段验收

- [ ] 能稳定 `Read` 本地玩家坐标与相机矩阵，重启游戏 5 次仍成功。
- [ ] 特征码命中唯一；BuildID 不符时拒绝启用。
- [ ] 外部 Overlay 能跟随窗口移动/缩放；最小化自动隐藏；鼠标可穿透。
- [ ] 内部 DLL 注入后游戏不崩；Present Hook 只绘制自己的 ImGui 窗口；关闭后原生画面无异常。
- [ ] `Unload` 后再次注入仍能工作（验证没有残留 Hook/线程/设备）。
- [ ] 明确记录本方案会被哪些检测面看到（参考 04 的矩阵）。
