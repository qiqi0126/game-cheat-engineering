# 07 稳定性、测试与交付

外挂的“强”一半在功能，一半在**不崩、不卡、可恢复、可重定位**。本文件提供构建、测试、性能预算、故障排查与发布清单。

---

## 1. 构建配置

### 1.1 推荐矩阵

| 项 | 默认 | 说明 |
|---|---|---|
| 编译 | MSVC 2022 v143，C++20，x64 Release | 外部/injector 都 x64；32 位游戏单独配置 |
| 优化 | `/O2 /Oi /GL /Gy /Gw /LTCG` | 发布启用；调试用 `/Od /Zi` 单独配置 |
| 异常 | 含 SEH 的模块用 `/EHa` | Hook 回调里需要 `__try/__except` |
| CRT | `/MT`（静态）或 `/MD` 都可 | 注入类用 `/MT` 减少目标机依赖；注意 CRT 线程/锁行为 |
| 符号 | Release `/DEBUG:NONE`，单独保存私有 PDB | 发布包不带 PDB/源码路径 |
| 警告 | `/W4 /permissive-` | 指针截断/未初始化必须清零 |
| 依赖 | MinHook、Dear ImGui（源码子模块）、DX11 SDK | 版本固定到 tag/commit；不要依赖系统安装路径 |

`templates/CMakeLists.txt` 给外部工程与内部 DLL 两种目标；ImGui/MinHook 目录需按实际子模块路径调整。

### 1.2 目录与配置纪律

- `src/core/` 只负责进程/驱动/内存/解析；`src/features/` 只读快照；`src/render/` 只读快照；`src/platform/` 放 Win32/DX11/Android 适配。
- 任何硬编码常量（偏移、键码、FOV、颜色、热键）要么进 `offsets.json`/`config.json`，要么进 `constexpr` 且有注释来源。
- 禁止在功能代码里 `OpenProcess`、`ReadProcessMemory`、`VirtualAlloc`；这些只允许出现在 core/resolver。
- 配置读取失败必须回退默认值并记录（内存中）错误，不得崩溃/写坏配置。

---

## 2. 运行时生命周期

```
[进程启动]
  → 初始化日志（内存环形缓冲，默认不落盘）
  → 加载/解密配置 → 校验范围 → 失败用默认
  → 打开进程/驱动/DMA → 枚举模块 → 计算 BuildID → 解析偏移
       ├─ 失败 → 只读诊断 UI / 退出（不启用写功能）
       └─ 成功 → 启动采集线程（Tick）→ 启动 Overlay/挂 Present
  → 主循环：热键边沿检测、看门狗、Panic
[退出/Panic]
  → 关闭写入/自瞄输出 → 停采集 → 停 Overlay → 卸载 Hook → 释放资源 → 退出
```

**必须遵守**：

- 起始顺序不能反：没有成功的 resolver 就不能起 Overlay 绘制真实数据（可以用“初始化中”占位）。
- 任何线程启动前设置 `std::atomic<bool> g_running`；线程 `while (g_running.load(std::memory_order_relaxed))`；退出时 `join`。
- 采集线程周期 `Sleep(8–16)`（约 60–120Hz）；Overlay 在 Present/消息循环中自然同步，不建额外刷新线程。
- 看门狗：`g_lastTick` 每帧更新；主线程/Overlay 检查 `now - g_lastTick > 1s` → 设置 `g_featuresEnabled=false`，尝试重启采集（最多 3 次），仍失败则只读诊断。
- Panic 键在 Overlay 线程和采集线程都用 `GetAsyncKeyState` 边沿检测（原子交换），不依赖菜单是否获得焦点；Panic 后停止鼠标输出并隐藏 Overlay，写类功能还原旧值。

---

## 3. 测试层级

### 3.1 静态检查

- `cl /analyze` 或 PVS-Studio/Clang-Tidy（可选）；重点：未初始化、缓冲区溢出、句柄泄漏、64 位截断。
- 用 `dumpbin /imports` 检查导入表没有奇怪/多余库；用 `strings` 扫描敏感字符串。
- 检查 PE 头：Release 不带 PDB 路径、不带 `/GS` 失败残留信息（可用但别泄露路径）。

### 3.2 数学与核心单测（可离线）

`scripts/cheat_math.py` 自带随机化自测，覆盖：

| 测试 | 期望 |
|---|---|
| 单位矩阵 W2S | 屏幕中心 (w/2, h/2) |
| 平移矩阵 | 世界 +10m 投影偏移正确 |
| w ≤ 0 | 返回无效/不绘制 |
| 屏幕外点 | `on_screen == false` |
| 角度归一 | `NormalizeDeg(370)==10`、`NormalizeDeg(-190)==170` |
| 平滑收敛 | 100 帧内收敛，无过冲（或按配置） |
| 预测 | 匀速目标 + 弹速，迭代 3 次后误差 < 1% |
| 椭圆夹取 | 任意大坐标落回边界内 |

C++ 侧通过同一公式写单元测试（或导出为 Python 参考实现对照）。

### 3.3 指针与异常值模糊测试

无需真实游戏即可用合成快照/假 Memory 源：

- 空指针、`0x1`、`0xDEADBEEF`、非对齐（+1）、内核地址（`0xFFFF800000000000`）、跨页末尾、刚释放页。
- 实体：`hp = NaN/±inf/-1/1e30`、`maxHp=0`、`team=9999`、`pos=NaN`、`dist>1e6`、`boneCount=10000`、`count=-1/INT_MAX`、字符串无 `\0`。
- 数组：`count=0`、`count=1e9`、`data=nullptr`、每个实体间隔 0、重复指针。
- 目标：全部无效、全部队友、全部可见/不可见、目标瞬间消失/切换。
- 结果：跳过错数据、不崩溃、内存不涨、降级为只读。

### 3.4 资源与 Hook 压力

- 菜单/ESP 开关切换 100 次：线程数、句柄数、GDI 对象、私有字节回到基线 ±5%。
- 注入/卸载循环 20 次（测试机）：无残留线程/设备/Hook；游戏不重启可再次注入。
- `ResizeBuffers` 200 次（改分辨率/全屏切换）：不崩、不黑屏、ImGui 字体/RTV 正确重建。
- 失焦/最小化/恢复 50 次：Overlay 无残影、不抢焦点、不卡输入法。
- 断网/重连/切地图 20 次：采集管线重解析、自瞄松手、无悬空指针。

### 3.5 性能预算（1080p，中端 CPU/GPU）

| 项 | 预算 | 测量 |
|---|---|---|
| 采集（≤200 实体） | ≤ 1.5ms/帧 | 高精度计时累加 |
| ESP 绘制（≤50 可见实体） | ≤ 2ms/帧 | ImGui/GDI 计时 |
| 自瞄目标选择 | ≤ 0.5ms/帧 | 计时 |
| 总 FPS 影响 | < 5–10% | 同场景开/关对比 3 次取中位 |
| 内存增长 | 30 分钟 < 2MB | 任务管理器/`GetProcessMemoryInfo` |
| GDI/User 对象 | 稳定不增长 | Task Manager 详细信息列 |

### 3.6 联机/服务端验证

- 训练场/自定义房间：先只读 ESP，观察 10 分钟；再开自瞄（低调参数）50 次击杀，检查回放/统计。
- 写入类逐个测试：改前记录旧值 → 按键 → 观察 → 松开恢复；服务端回滚/踢出则记录并默认关闭该功能。
- 行为分布：导出瞄准日志（仅在调试构建），统计反应时间/转速/爆头率；确认默认参数落在正常玩家范围。
- 更新回归：每换一次游戏 BuildID，重跑 3.2–3.5；旧的“已验证”不能沿用。

---

## 4. 兼容性矩阵

| 维度 | 必测值 |
|---|---|
| 系统 | Windows 10 22H2、Windows 11 23H2/24H2（x64） |
| 显示 | 1920×1080、2560×1440、3840×2160、3440×1440 带鱼屏 |
| 模式 | 窗口化、无边框、独占全屏（记录 Overlay 限制） |
| DPI | 100%、125%、150%、多显示器不同缩放 |
| GPU | NVIDIA、AMD、Intel 核显至少各一台/一次 |
| 语言/字体 | 中文字体可用；字体缺失回退默认（不能崩） |
| 游戏状态 | 大厅、加载、死亡、观战、切图、结算、最小化、Alt-Tab |
| 反作弊状态 | 启动前/启动后加载、服务重启、更新后 |

性能/兼容结果写入 `TEST_REPORT.md`，附构建号、系统、GPU、分辨率与数值。

---

## 5. 崩溃与故障排查表

| 症状 | 高概率原因 | 处理 |
|---|---|---|
| 一开 ESP 就崩 | W2S 矩阵错/实体指针悬空/绘制数组越界 | 关闭绘制只跑采集；打印首个坏实体字段；给每步加边界校验；用已知点验证矩阵 |
| 注入瞬间崩 | `DllMain` 里做重活/CRT 未就绪/手动映射重定位缺失 | 只建线程；映射器检查 reloc/TLS/import；试 `LoadLibrary` 注入对照 |
| 玩几分钟黑屏/驱动重置 | RTV 未重建、Present 重入、ImGui 资源泄漏 | 检查 `ResizeBuffers`、`in_hook` 守卫、`ImGui_ImplDX11_InvalidateDeviceObjects` |
| 切图后外挂失效/崩溃 | 旧 `world`/实体指针失效、缓存未清 | 监听 `world` 变化；每帧校验 pawn/uid；切图清空快照与目标 |
| 自瞄抖/过冲 | 平滑系数按帧、目标切换无滞后、预测错位 | 改时间基 `1-exp(-k*dt)`；加 switchPenalty；核对坐标系/弹道 |
| 屏幕坐标整体偏/反 | 矩阵布局、DPI、窗口客户区坐标、Y 翻转 | 先画本地位置/屏幕中心十字；核对 DPI aware 与客户区 origin |
| 菜单点击穿透/点不到 | `WS_EX_TRANSPARENT` 始终开/未切前台 | 菜单打开时清 `WS_EX_TRANSPARENT`，关闭时加回；不要抢焦点方式错误 |
| 驱动蓝屏 0x50/0xC0000005 | 读了无效地址/未 `__try`、用户缓冲指针未校验 | 看 dump：`!analyze -v`；所有 `MmCopyVirtualMemory` 包 SEH；校验长度溢出 |
| 驱动蓝屏 0x139/0x1A | 卸载时线程/定时器仍访问设备、栈溢出 | 停线程/定时器后再卸载；增大内核栈；Driver Verifier 复测 |
| 更新后所有功能失效 | BuildID 变/偏移变/特征码失效/AC 加固 | 先跑只读诊断；重新 dump/定位；不要沿用旧值；查 AC 模块变化 |
| 服务端回滚改值 | 服务端权威/校验 | 写入类默认关；改 Packet 或只保留本地表现；不要向用户保证 |
| 手柄/键鼠无响应 | Hook 输入方式错误/管理员权限/UIPI | 避免低级 `SendInput` 与 UIPI 冲突；用原始输入或游戏内函数；管理员启动测试 |
| 内存持续上涨 | 每帧 new/string、字体/RTV 泄漏、事件未解绑 | 热路径零分配；对象池；`Resize` 释放；用 CRT 泄漏检测/Process Explorer 对比 |
| AC 更新后秒封 | 驱动/模块/特征被识别 | 按参考 04 重新做检测面自测；停用高调功能；换 DMA/架构；不要在封禁账号上反复试 |

**调试原则**：能离线复现就不在联机环境调；能只读定位就不开写；能在测试机复现就不在主号试；每次只改一个变量。

---

## 6. 发布清单

- [ ] `README.md`：目标版本、假设、构建命令、运行方式、热键、默认配置、已知边界。
- [ ] 二进制/脚本版本号、BuildID、哈希；与 `offsets.json` 对应。
- [ ] Release 包不含 PDB、源码路径、测试脚本、明文偏移表、调试控制台。
- [ ] 默认配置为低调档（参考 04 第 11 节）；Panic 键与还原逻辑实测。
- [ ] `DETECTION_MATRIX.md` 填写完整，残余风险诚实标注。
- [ ] `TEST_REPORT.md`：构建号、系统、通过项、未验证项、性能数据。
- [ ] 卸载/回滚：驱动服务删除命令、注入器卸载步骤、原文件备份；游戏更新后如何重定位。
- [ ] 许可/来源：第三方库（MinHook/ImGui/驱动模板）保留 license；不包含来路不明二进制。
- [ ] 安装包校验和（SHA-256）；禁止“永久免检/百分百不封”文案。

---

## 7. 版本与回滚

- 每次发布打 tag：`v<game_version>-<cheat_version>`；保存该版 offsets、config 默认值、二进制 SHA-256。
- 游戏更新后旧版立即标 `stale`；不要自动把旧偏移套到新 BuildID。
- 驱动/系统级组件增加 `uninstall.ps1`（停服务、删服务、删文件、恢复设置）；保留系统还原点/VM 快照。
- 对用户明确说明更新步骤/回滚步骤；不静默更新驱动或系统配置。

---

## 8. 自动化自检入口

```powershell
python scripts\validate_skill.py        # 校验技能包结构、引用、模板/脚本
python scripts\cheat_math.py            # W2S/角度/平滑/预测自测
python scripts\pattern_scan.py --self-test
python scripts\pattern_scan.py --file C:\path\TARGET.exe --pattern "48 8B 05 ?? ?? ?? ?? 48 85 C0"
python scripts\aim_sim.py --self-test   # 自瞄收敛/反应时间/过冲模拟；加 --rate/--jitter-px/--hz 调参
```

这些脚本在 `scripts/`，零第三方依赖（仅标准库）；`validate_skill.py` 通过后技能包才算可交付。
