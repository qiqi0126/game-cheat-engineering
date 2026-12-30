# 模板使用说明

这里的文件是**可改的起点**，不是“填空即免检”的成品。数值偏移全部是占位，必须按参考 01 用 SDK dump/特征码验证后替换；驱动/注入/反作弊相关内容先读参考 02、04、05、06。

## 文件地图

| 文件 | 用途 |
|---|---|
| `external_core.hpp/.cpp` | 外部进程：按进程名打开、最小权限、模块枚举、安全读写、特征码扫描、RIP32 解析 |
| `external_overlay.cpp` | 独立透明 Overlay（GDI 双缓冲 + 颜色键 + 鼠标穿透）；目标是 `TARGET_GAME.exe` 时对齐客户区，不在时显示动画自测框；`END` 退出 |
| `internal_dll.cpp` | 内部 DLL：DX11 Present/ResizeBuffers Hook + ImGui 菜单 + WndProc 输入 + 有序卸载；`Insert` 菜单、`END` 卸载 |
| `kernel_driver.c` | WDM 内核读写驱动：METHOD_BUFFERED、IOCTL、PID/地址/长度校验、`__try/__except`、卸载清理 |
| `config.json` | 默认配置（低调档）与范围示例 |
| `offsets.example.json` | 偏移/特征码/BuildID 数据结构示例 |
| `frida_il2cpp.js` | 安卓 Unity IL2CPP 原生 Hook 模板（按 RVA + 字段偏移） |
| `CMakeLists.txt` | 外部 Overlay 与内部 DLL 的构建脚本（驱动用 WDK 单独建） |

## 1. 外部 Overlay

依赖：Visual Studio 2022（MSVC x64）+ CMake。

```powershell
cmake -S templates -B build-ext -A x64
cmake --build build-ext --config Release
# 先不启动游戏，验证透明/穿透/绘制：
.\build-ext\Release\external_overlay.exe
# 目标运行后：对齐游戏客户区（独占全屏请改无边框窗口）
.\build-ext\Release\external_overlay.exe TARGET_GAME.exe
```

- 自测模式会画 3 个动画框和准星；画面应可以看见，但鼠标点击能穿透到桌面/游戏。按住 `END` 退出。
- 正式 ESP：把 `DrawDemo()` 换成“读取 `FrameSnapshot` → `WorldToScreen` → 绘制列表”；**不要在 Overlay 线程读游戏内存**。GDI DIB 每帧重建仅用于演示，正式版应缓存位图/字体/画笔。
- 颜色键是 `RGB(1,0,1)`（近黑），不要拿它当 ESP 颜色；正式项目建议换 D2D/DirectComposition 或 D3D11 透明合成获得抗锯齿/alpha。
- `SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE)` 只是降低普通截图捕获的辅助手段，不能阻止内核截图。
- 默认窗口类/标题是中性占位名，发布前随机化。

## 2. 内部 DLL

依赖：Dear ImGui 源码 + MinHook 源码（CMake 会从 `IMGUI_DIR`、`MINHOOK_DIR` 取）。

```powershell
git clone --depth 1 https://github.com/ocornut/imgui.git templates/third_party/imgui
git clone --depth 1 https://github.com/TsudaKageyu/minhook.git templates/third_party/minhook
cmake -S templates -B build-int -A x64 -DBUILD_INTERNAL=ON `
      -DIMGUI_DIR="$PWD\templates\third_party\imgui" `
      -DMINHOOK_DIR="$PWD\templates\third_party\minhook"
cmake --build build-int --config Release
```

- 产物：`build-int/Release/RenderService.dll`。注入方式自选（调试阶段可用任意注入器；长期使用参考 `references/02` 手动映射与考虑检测面）。
- 进入游戏后按 `Insert` 显示菜单；再按隐藏；按 `END` 或点“Unload”卸载 Hook 并退出 DLL。
- D3D11 游戏默认有效；D3D12/Vulkan 游戏需替换 Hook 点（D3D12 同为 swapchain Present；Vulkan 用 layer 或 `vkQueuePresentKHR` 的 vtable/对象 Hook）。
- `internal_dll.cpp` 是 UI/生命周期骨架；把 `DrawCheatUi()` 接到你的功能模块。修改 Hook 后务必验证：开关 100 次、改分辨率/全屏切换、卸载后原画面正常、再次注入可用。
- 已知限制（模板故意保留简单）：交换链被整个重建（部分全屏切换/DXGI 重建场景）时只重挂钩子/未重新取 `g_sc`；生产版需在 Present 中检测 `swapchain` 变化并重初始化；ImGui 在异常后 `g_imguiReady=false`，卸载时的对象释放需按实际项目补全；`WndProc` 重入/输入法/光标显示需按游戏验证。

## 3. 内核驱动

用 Visual Studio + WDK 新建 “Kernel Mode Driver, Empty (WDM)”，把 `kernel_driver.c` 加入并改后缀/编译为 `.sys`；或按 WDK 命令行：

```powershell
# 示例（在 WDK 开发者命令行中，路径按本机调整）
msbuild kernel_driver.vcxproj /p:Configuration=Release /p:Platform=x64
```

- 设备名、符号链接、IOCTL 码是占位：正式构建**必须随机化**（设备名/符号链接见文件顶部；IOCTL 功能号 0x800–0xFFF 为 vendor 可用范围）。
- 用户态调用结构（与驱动布局一致，注意 `MEM_WRITE_REQ` 的 `data` 偏移为 16）：

```cpp
#pragma pack(push, 1)?  // 不需要；保持自然对齐，偏移用 offsetof 计算
struct MemReadReq  { ULONG pid; ULONG size; ULONG64 address; };            // sizeof = 16
struct MemWriteReq { ULONG pid; ULONG size; ULONG64 address; UCHAR data[1]; }; // offsetof(data) = 16
constexpr size_t kWriteHeader = offsetof(MemWriteReq, data);
```

- 读：输入 `MemReadReq`(16 字节)，输出缓冲 ≥ `size`；驱动把数据写回 `SystemBuffer` 起始处，返回后输出缓冲即数据。
- 写：输入缓冲长度 = 16 + size（data 紧跟头部），输出长度 0。
- 先在 VM 快照 + 测试签名环境验证：`sc create` → `sc start` → 读/写测试 → `sc stop` → `sc delete`；用 Driver Verifier 和 `!analyze -v` 查蓝屏。
- 不要把它扩展成任意内核读写服务；仅目标进程用户态内存。生产强反作弊环境请评估 DMA（参考 05）。

## 4. Frida 模板

1. `Il2CppDumper` 生成 `dump.cs`；找 `Player$$Update` 的 RVA 与 `hp/maxHp/team/alive` 字段偏移。
2. 修改 `frida_il2cpp.js` 里的 `CFG`（全是占位）。
3. `adb push frida-server ...`（测试机），运行 server；执行：

```bash
frida -U -f com.target.game -l frida_il2cpp.js --no-pause
```

- 模板用 `this + offset` 直接读写字段，不依赖 bridge；方法被内联/裁剪时换一个能拿到 Player 实例的方法 Hook。
- 默认只做“低血量节流回血”示例，写入间隔 ≥200ms；真实功能加按键门控与配置。
- 长期使用不要依赖默认 `frida-server` 名字/端口，见参考 06。

## 5. 配置/偏移模板

- `config.json` 默认只开 ESP，自瞄/扳机/杂项写入默认关；加载时校验范围，非法值回退默认。
- `offsets.example.json` 中所有数值是占位（`verified:false`）；换成实际 dump/特征码结果，运行期用结构自检确认后再启用写功能。

## 6. 自检

```powershell
python ..\scripts\validate_skill.py
python ..\scripts\cheat_math.py
python ..\scripts\pattern_scan.py --self-test
```

C++ 模板未在本包内编译（依赖 MSVC/ImGui/MinHook/WDK 环境）；编译器可用时先修到零警告，再做参考 07 的测试矩阵。
