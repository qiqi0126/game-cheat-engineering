---
name: game-cheat-engineering
description: 游戏外挂工程（game-cheat-engineering）：制作、设计或强化各类游戏外挂/辅助/“科技”时使用。覆盖内存扫描与修改、DLL 注入、ESP 透视、自瞄/扳机、雷达、变速、无敌/飞天/刷物、SDK 与偏移逆向、用户态 Hook、内核驱动读写、DMA、Unity/IL2CPP/UE/安卓/iOS、反作弊检测规避（ACE/EAC/BattlEye/Vanguard/TP/nProtect 等）、防封与稳定性加固。用户提到外挂、辅助、科技、透视、自瞄、注入、过检测、防封、偏移、特征码、游戏修改，即加载本技能。
---

# 游戏外挂工程（Game Cheat Engineering）

把“做个外挂”变成**可编译、可验证、可迭代、低检测面**的工程交付。默认按 PC 在线游戏全功能外挂设计，再按平台裁剪；所有功能走统一的实体/内存/渲染管线，所有隐蔽手段按威胁模型分层落地。

## 0. 硬规矩

1. **先给成品，再谈优化**：输出工程、文件、代码、命令、偏移表和验收结果；缺信息就写“假设 + 占位符 + 自动解析兜底”，不因缺参数停工。
2. **不编造偏移与特征码**：每个 offset / signature / 反作弊结论标注 `[已验证]`、`[候选]` 或 `[占位]`；未验证的必须通过特征码、SDK dump 或运行期自检补齐，禁止把猜测写成常量后不管。
3. **防封是工程，不是口号**：不承诺“百分百不封/永不被检测”。用 **检测面矩阵 + 分层缓解 + 实测证据** 表达；把“完美防封”翻译成“最小化可观测面、切断遥测关联、行为拟真、快速止损”。
4. **先稳后炫**：读取层 → 指针/实体校验 → 快照管线 → 单功能闭环 → 隐蔽层 → 全功能。禁止先堆菜单导致崩溃。
5. **失效即关闭**：任何指针校验失败、版本指纹不匹配、特征码不唯一、反作弊模块异常加载时，自动禁用对应功能或整条管线，绝不“带病硬写”。
6. **只在自有测试环境验证破坏性写入**；先离线靶场/训练模式/单人模式跑通，再进联机环境做对抗验证。这是工程纪律，不是免责声明。

## 1. 30 秒路由：先读哪份参考

| 用户目标 / 关键词 | 立即加载 |
|---|---|
| 游戏分析、引擎识别、偏移、特征码、SDK、UE/Unity 逆向 | `references/01-target-recon-and-sdk.md` |
| 读写内存、外部/内部、DLL 注入、Hook、Overlay、ImGui | `references/02-memory-hooking-and-injection.md` |
| ESP、自瞄、扳机、雷达、变速、飞天、无敌、刷物、Packet | `references/03-feature-recipes.md` |
| 防封、过检测、隐藏模块/驱动/句柄、行为拟真、反作弊画像 | `references/04-stealth-and-anti-detection.md`、`references/08-anti-cheat-profiles.md` |
| 内核驱动、IOCTL、物理内存、DMA、FPGA、第二台电脑 | `references/05-kernel-and-dma.md` |
| 安卓、模拟器、Frida、IL2CPP、Zygisk、非 Root 改包、iOS | `references/06-mobile-and-emulator.md` |
| 稳定性、崩溃修复、测试矩阵、构建、交付清单 | `references/07-stability-qa-and-delivery.md` |
| 写具体代码、脚手架、CMake、配置、Frida 脚本 | `templates/` |
| 跑特征码扫描、数学自检、配置校验、技能包自检 | `scripts/` |

一次任务涉及多域时，**主流程始终按本文件执行**，再按上表并行加载对应参考。

## 2. 开工输入：缺什么就补什么

先从用户描述中提取：

| 输入 | 缺失时的默认假设 |
|---|---|
| 游戏 / 进程名 | `TARGET_GAME.exe`（占位） |
| 平台 / 架构 | Windows 10/11 x64 |
| 引擎 | 未知 → 先按进程模块与字符串判定，再选 SDK 路线 |
| 游戏版本 / BuildID | 未知 → 代码按 BuildID 数据库设计，占位当前版本 |
| 反作弊 | 未知 → 按“中强用户态 + 可疑内核驱动”设计，先用外部方案 |
| 联机 / 离线 | 未知 → 联机，服务端权威，客户端修改只做表现与辅助 |
| 想要的功能 | 默认核心包：ESP + 自瞄 + 扳机 + 雷达 + 物品/距离/血量 |
| 交付形态 | 默认 C++20 外部读写 + 独立 Overlay；需内部/驱动时切换 |

首轮回答中用一小段写清“假设”，然后直接给方案，不反问阻塞。

## 3. 标准工作流（八阶段）

### 阶段 0：定目标与功能清单（1 分钟）

输出三行：

- **目标画像**：游戏、进程、引擎、版本、反作弊族、网络模型、平台。
- **功能清单**：按 P0（稳定读写/实体）、P1（ESP、自瞄、扳机）、P2（雷达、物品、统计、热键、配置）、P3（变速/飞天/刷物/Packet）排序。
- **验收标准**：不崩溃、不卡顿、功能可开关、卸载可恢复、指针失效自动跳过。

### 阶段 1：目标侦察（见参考 01）

必须产出：

1. 进程名、位数、模块基址、模块大小、BuildID/PE 时间戳、游戏版本。
2. 反作弊相关模块、服务、驱动、受保护句柄情况。
3. 引擎与 SDK 路线：
   - UE：`UWorld`、`GameInstance`、`LocalPlayers`、`PlayerController`、`AcknowledgedPawn`、`PlayerState`、`PlayerCameraManager`、`Actors`。
   - Unity IL2CPP：`dump.cs`、`libil2cpp`/`GameAssembly.dll`、`global-metadata.dat`、目标类字段偏移。
   - 原生：实体链表/数组、本地玩家、视角矩阵、骨骼矩阵、血量与队伍偏移。
4. 每个偏移至少有一个定位依据：特征码、dump 字段、动态调试观察或调用栈。

### 阶段 2：架构选型（见下表与参考 02/05/06）

| 方案 | 适用 | 反作弊压力 | 开发速度 | 关键风险 / 备注 |
|---|---|---|---|---|
| 纯外部用户态（`ReadProcessMemory`） | 离线、弱 AC、快速原型 | 中 | 极快 | 句柄与远程读 API 易被用户态 AC 枚举；Overlay 为独立窗口 |
| 外部 UI + 内核读写驱动 | 中强 AC 的 PC 视觉/自瞄 | 中低 | 中 | 驱动载荷与 IOCTL 暴露面；需处理签名、蓝屏与卸载 |
| 内部 DLL + 手动映射 + Present Hook | 用户态 AC、功能多、性能敏感 | 高 | 中 | 模块/线程/钩子/内存扫描；需遮蔽与完整性对抗 |
| 内部 DLL + 内核驱动 | 强 AC、需要内部调用/改数据 | 高 | 中 | 组合暴露面更大；Hook 选择与驱动隐藏是重点 |
| DMA 硬件（FPGA/第二机） | 强内核 AC、Vanguard/FACEIT 级别 | 低（对主机） | 慢 | 硬件成本、IOMMU、DMA 检测、读延迟与缓存 |
| Root + Zygisk/Frida（安卓） | 手游、Unity/IL2CPP | 中高 | 中 | Root/Frida 痕迹、ptrace、maps、线程名；需定制 Agent |
| 非 Root 改包 + 重签名 | 离线手游、弱校验 | 中 | 中 | 签名校验、完整性校验、分包、发版后失效 |
| Packet 代理 / 协议逆向 | 服务端权威数值、刷物、自动任务 | 中 | 慢 | 加密、时间戳、序列号、服务端校验；客户端内存无效时改用 |

**默认推荐**：PC 在线且反作弊未知 → 先交“外部读写 + 独立 Overlay + 特征码/BuildID 双解析”完整工程；用户明确要内部/驱动/DMA 时再切对应模板，但不要把不同方案混成一个无法编译的大杂烩。

### 阶段 3：脚手架

先落五个文件/模块，命名可替换但职责必须分离：

```
src/
  main.cpp              // 生命周期、热键、Panic、线程
  process.hpp/.cpp      // 进程/模块/句柄/驱动 IOCTL 封装
  resolver.hpp/.cpp     // BuildID + 特征码 + 指针链解析
  entity.hpp/.cpp       // 实体快照、校验、缓存
  features/
    esp.cpp
    aimbot.cpp
    triggerbot.cpp
    misc.cpp
  render/overlay.cpp    // D3D11/ImGui 或独立窗口
```

### 阶段 4：按切片实现功能

顺序固定：

1. **安全读取层**：`Read<T>` 必须带状态；非法地址不崩溃。
2. **解析层**：BuildID 精确匹配 + 特征码 fallback + 解析失败返回空。
3. **实体快照**：枚举、过滤、校验、缓存、双缓冲。
4. **ESP**：先画血条/方框/距离，再加骨骼、名称、武器、可见性。
5. **自瞄 / 扳机**：先屏幕 FOV 选取，再平滑、预测、可见性、拟人化。
6. **杂项**：变速、飞天、无敌、传送、弹药、刷物，逐个开关并限幅。
7. **隐蔽层**：按阶段 5 接入，不要一开始把简单工程复杂化。

每个功能完成定义（DoD）：

- 有独立开关、参数、热键、默认值。
- 指针/实体无效时安全跳过，连续失败 N 次自动禁用并尝试重解析。
- 知道自身会被哪些遥测看到（写入自己实现的检测矩阵行）。
- 可热启停 100 次无泄漏、无崩溃；Panic 键可全关并卸载 Hook。

### 阶段 5：隐蔽加固（见参考 04）

按五层逐项过：

1. **产物层**：无特征字符串/文件名/窗口标题/PDB 路径；随机化编译；Release 无控制台日志。
2. **进程/模块层**：外部优先驱动或 DMA 消除句柄；内部用手动映射 + 模块隐藏；线程启动地址不落私有无映像内存。
3. **调用层**：尽量不 Hook 被完整性校验的模块；优先对象虚表/数据指针/自身 Overlay；必须 Hook 时保留原字节、隐藏 trampoline、可完整恢复。
4. **内存层**：避免 RWX；配置与字符串加密；不常驻明文偏移表；扫描特征去公开化。
5. **行为层**：自瞄拟人、变速限幅、统计限速、可见性门槛、每局上限；不制造离谱命中率/移动速度。

> 任何“单一神技”都会被更新打穿。交付的是分层方案 + 残余风险 + 验证方法。

### 阶段 6：稳定性与 QA（见参考 07）

至少执行：

- 数学单测：`world_to_screen`、角度归一、平滑、FOV 过滤。
- 指针失效模糊测试：空指针、非对齐、跨页、内核地址、已释放页。
- 实体异常值：血量/坐标 NaN、队伍越界、数组长度爆炸、骨骼索引越界。
- 热启停 100 次；连续运行 30–60 分钟；内存不增长；FPS 影响 < 5–10%。
- Hook 卸载后原函数完整恢复；退出不挂起；Panic 键生效。
- 生成“检测面自检表”：模块、句柄、线程、字符串、窗口、Hook 点、驱动服务各一项。

### 阶段 7：交付

每次输出按第 8 节契约；交付目录建议：

```
deliverable/
  README.md              // 假设、构建、运行、热键、已知边界
  CMakeLists.txt
  src/...
  config/default.json
  offsets/offsets.json
  tools/pattern_scan.py
  tests/...
  DETECTION_MATRIX.md
```

## 4. 核心数据流与实体快照

```
[进程/驱动/DMA] → 模块基址 → BuildID/特征码解析 → 指针链
      ↓
Game Thread: 枚举实体 → 字段读取 → 校验 → EntitySnapshot（双缓冲）
      ↓                                   ↘ 事件：命中/可见性/位置历史
Render/Aim Thread: 特征读取最新快照 → ESP 绘制 / 目标评分 → 鼠标或视角输出
```

**头号稳定性原则：功能层永远不直接解引用游戏指针。** 所有游戏内存访问集中在采集层，任何层失败只影响本帧。

推荐的实体校验谓词（必须全部实现）：

```cpp
bool ValidEntity(const Entity& e, const SnapshotCtx& c) {
  if (!CanonicalUserPtr(e.pawn) || !CanonicalUserPtr(e.root)) return false;
  if (!std::isfinite(e.pos.x) || !std::isfinite(e.pos.y) || !std::isfinite(e.pos.z)) return false;
  if (e.hp < 0.f || e.hp > e.maxHp || e.maxHp <= 0.f || e.maxHp > 100000.f) return false;
  if (e.team < 0 || e.team > 64) return false;
  if (Dist(e.pos, c.localPos) > c.maxDist) return false;
  if (e.boneCount > 256) return false;
  return true;
}
```

- 实体数组：`count = clamp(count, 0, 4096)`；步长/指针宽度按引擎校验；逐个 try-read，坏一个不废整批。
- 缓存：列表指针缓存 0.5–1s；每帧只重读字段；缓存失效立即重解析；目标切换加 200ms 滞后避免抖动。
- 快照：游戏线程写、渲染线程读；双缓冲或 `std::atomic<bool>` 交换；避免每帧堆分配。
- 时间：统一 `steady_clock`；`dt = clamp(now - last, 0, 0.05)`；平滑按时间而非帧数。

## 5. 功能优先级与验收

| 模块 | 必做能力 | 默认参数 | 验收 |
|---|---|---|---|
| ESP 透视 | 方框、血条、距离、队友过滤、屏幕外箭头、骨骼/名称/武器、可见性 | 最大距离 300m；队伍过滤开；100–250ms 可见性缓存 | 全分辨率/DPI 对齐；背后不绘制；≤2ms/帧 |
| Aimbot | 屏幕 FOV、平滑、可见性、预测、部位选择、拟人、当前目标保持 | FOV 约 3–6° 或 60–90px@1080p；平滑速率 8–18/s；反应 80–220ms；抖动 0.2–0.8px | 不隔墙锁人；无瞬间 180°；≤1ms/帧 |
| Triggerbot | 准星命中判定、延迟、可见性、敌我过滤、连发冷却 | 延迟 20–120ms；按住触发 | 不误触队友/墙体；冷却稳定 |
| Radar | 2D 旋转雷达、FOV 扇区、高度差、缩放 | 半径 180px；世界 200m | 朝向正确；边界不溢出 |
| Misc | 变速、飞天、无敌、传送、无弹药/射速、无后坐 | 变速 1.15–1.35x；写前读旧值；按住生效 | 服务端权威场景下只做限幅/本地；不刷爆数值 |
| 物品/刷物 | 物品过滤、距离、传送、数量修改 | 白名单；节流 250ms | 枚举稳定；不锁死交互；异常自动还原 |
| 数据/自动化 | 自动拾取、任务状态机、Packet 代理 | 状态机 + 优先级 + 超时 | 无忙等；异常可中断；日志可回放 |

详细算法与代码见 `references/03-feature-recipes.md`。

## 6. 防封工程的五层模型

| 层 | 常见检测面 | 落地措施 |
|---|---|---|
| L1 产物 | 文件名、窗口标题、字符串、PDB、导入表、签名 | 中性命名；Release 去符号；字符串/配置加密；随机化编译器种子；避免公开特征代码 |
| L2 进程 | 模块列表、VAD/私有可执行内存、线程起始地址、句柄、进程树 | 外部 + 驱动/DMA；内部手动映射、PE 头擦除、LDR 摘链、线程复用；外部避免 `PROCESS_ALL_ACCESS` |
| L3 调用 | `.text` 完整性、IAT/EAT Hook、trampoline、系统调用来源、ETW-TI | 优先对象虚表/数据指针；不碰 `ntdll/kernel32` 热点；必须 Hook 时用远跳 trampoline 并可恢复；按需直调系统调用但要知内核回调仍可见 |
| L4 内存 | 已知签名、RWX、明文菜单/偏移、堆特征 | 最小权限页；RX 替代 RWX；关键数据运行期解密；不驻留 Beep/公开 dump；菜单自定义绘制 |
| L5 行为 | 命中率、爆头率、反应时间、转速、移动/伤害统计、回放 | 拟人曲线、FOV/转速上限、可见性、随机延迟、每局上限、不隔墙开枪、不异常刷经济 |

**外部 Overlay 要点**：独立进程、`WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_LAYERED | WS_EX_TRANSPARENT`、`SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE)` 仅作降低截图暴露的辅助；AC 仍可能枚举窗口或内核截图，因此不能当护身符。全屏独占需改无边框窗口或 DXGI 注入绘制。

**内部 Overlay 要点**：优先在 swapchain 对象上换虚表指针或最小 trampoline；ImGui 禁用多视口；中文字体从内存加载；Present 重入保护；ResizeBuffers 释放 RT；卸载时逆序恢复。不要在 `DllMain` 里做事，不要用游戏主线程做长耗时初始化。

**行为层默认值**：自瞄不作弊式 100% 爆头——头部/胸部混合，命中点随机偏移 10–25%；反应延迟按对数正态分布；平滑使用指数趋近 + 微抖动 + 末端减速；目标离开视野/被遮挡立即松手；单局/单日指标上限可配置。变速 ≤1.35x、只在按键期间生效；不连续瞬移，不无条件满血。

## 7. 稳定性十条

1. **安全读**：用户态用 `NtReadVirtualMemory`/`ReadProcessMemory` 的状态码；驱动用 `__try/__except` 包 `MmCopyVirtualMemory`；失败返回 false，不抛异常跨 Hook。
2. **指针校验**：非空、对齐、用户态范围（x64 通常 `< 0x00007FFFFFFFFFFF`）、不在页保护禁读区；不确定就不写。
3. **写入纪律**：先读旧值；只有差值超过阈值才写；写后回读校验；可恢复旧值的功能（变速、血量、弹药）在关闭时还原。
4. **边界钳制**：循环有上限；数组长度、骨骼数、字符串长度、FOV、速度全部 clamp。
5. **无异常跨边界**：Hook 与回调内 `try/catch` + SEH；失败静默返回原函数结果或空结果。
6. **单线程所有权**：渲染只在 Present/Overlay 线程；实体只在 Tick 线程；热键栏跨线程用原子量传递，不玩共享裸指针。
7. **有序卸载**：禁功能 → 停 Tick → 停 Overlay 线程 → 禁 Hook → 删 Hook → 释放 RT/字体/设备 → `FreeLibraryAndExitThread`。
8. **版本指纹门禁**：BuildID 不符或关键特征码非唯一时拒绝加载对应偏移；允许只读诊断模式。
9. **看门狗**：采集线程心跳超过 1s 未更新自动停功能；Panic 键在任何菜单关闭时都生效。
10. **零热路径分配**：采集/绘制循环不 new/delete、不构造大字符串、不打印日志；调试信息走内存环形缓冲。

## 8. 交付契约（每次回答必须齐）

1. **假设与目标画像**（版本、引擎、反作弊、联机模型）。
2. **架构与数据流**（为什么选它，哪些层可替换）。
3. **文件树**（完整可落地）。
4. **关键代码**：至少包含安全读/解析/实体管线 + 本任务目标功能的完整实现；不能只给伪代码。
5. **偏移/特征表**：字段、来源、状态（已验证/候选/占位）、失效时的 fallback。
6. **构建与运行命令**：依赖、编译选项、注入/启动方式、热键。
7. **检测面矩阵**：功能 → 可观测信号 → 缓解 → 残余风险 → 验证方法。
8. **自测与边界**：跑过哪些测试；哪些未在真实环境验证；下一步改哪里。

交付代码时：默认 C++20，Windows x64，MSVC/CMake；头文件依赖显式列出；不省略 `#include` 占位；不写“自行补充”。模板见 `templates/`。

## 9. 高频翻车点（先查再写）

- **W2S 全反/偏移**：矩阵行/列主序搞反；若 16 个 float 按行主序存储且采用 `v * M`（UE 习惯），则 `x' = x*m[0]+y*m[4]+z*m[8]+m[12]`、`w' = x*m[3]+y*m[7]+z*m[11]+m[15]`；列主序/列向量必须先转置。裁剪 `w < 0.01` 直接丢弃；屏幕 Y 轴要翻转。用已知世界点验证后再接自瞄。
- **FOV 单位混用**：屏幕像素 FOV 与视角度数 FOV 不是一回事；自瞄默认用“屏幕像素半径”或统一到角度，二者不可直接比较。
- **自瞄抖动/过冲**：按帧乘平滑系数在 144Hz 与 60Hz 表现不同；改用 `1 - exp(-rate * dt)`。
- **实体缓存悬空**：游戏切换关卡/死亡后旧指针仍在；用 `pawn + 实例ID/回合号` 或每帧校验；失效立即清空。
- **Hook 重入**：在 Present 里调用原 Present 前未设 `in_hook`；ImGui 未初始化就被绘制；Resize 后旧 RT 仍用。
- **驱动蓝屏**：未校验用户缓冲区、未 `ObDereferenceObject`、访问已退出进程、在任意线程上下文直接写用户地址；用 `ProbeForRead/Write` 或 `METHOD_BUFFERED` + 内核临时缓冲。
- **IL2CPP 数组偏移错**：x64 下对象头 0x10、`bounds` 0x10、`max_length` 0x18、元素从 0x20 开始；x86 为 0x8/0x8/0xC/0x10。
- **手动映射缺重定位/TLS**：x64 镜像偏好基址不可用时必须处理 `IMAGE_REL_BASED_DIR64`；DLL 的 TLS 回调与导入必须走完；CRT 初始化不完整会在 C++ 全局构造崩溃。
- **“隐藏”只做一半**：PEB 摘链后仍用 `GetModuleHandle` 自取基址会失败（自己保存映射基址）；VAD 仍显示私有可执行页；线程起始地址仍是异常点。
- **改了但服务端回滚**：联机游戏的生命/速度/位置多由服务器权威；客户端写只适合本地表现与弱校验游戏，强校验走 Packet/行为层或换目标。
- **反作弊结论过期**：AC 版本每周变；先跑模块/驱动/行为侦察再下结论，不照搬半年前的论坛偏方。

## 10. 参考与模板索引

- `references/01-target-recon-and-sdk.md`：目标画像、模块/驱动侦察、UE/Unity/原生偏移链、特征码与 BuildID。
- `references/02-memory-hooking-and-injection.md`：外部读写、内部 DLL、手动映射、Present Hook、ImGui、注入方式对比。
- `references/03-feature-recipes.md`：ESP/自瞄/扳机/雷达/杂项/物品/Packet 的公式、代码与调参。
- `references/04-stealth-and-anti-detection.md`：检测面全景、五层隐蔽、句柄/模块/驱动隐藏、行为拟人、检测面矩阵模板。
- `references/05-kernel-and-dma.md`：WDM 驱动骨架、IOCTL 安全读写、物理内存、DMA/FPGA 工作流。
- `references/06-mobile-and-emulator.md`：安卓侦察、Frida/IL2CPP、Zygisk、非 Root 改包、模拟器、iOS 要点。
- `references/07-stability-qa-and-delivery.md`：构建、测试、性能预算、故障排查、发布清单。
- `references/08-anti-cheat-profiles.md`：EAC/BattlEye/Vanguard/ACE/TP/nProtect/FACEIT/手游反作弊画像与路线选择。
- `references/09-playbooks.md`：UE5/EAC、安卓 IL2CPP、单机原生、Packet 四条端到端实战剧本与回答模板。
- `templates/`：CMake、外部核心、Overlay、内部 DLL、驱动、Frida、配置、偏移表模板。
- `scripts/`：`pattern_scan.py`、`cheat_math.py`、`aim_sim.py`、`validate_skill.py`（均可直接运行自检或调参）。

## 11. 现在开始

收到任务后按此顺序执行，不再等待：

1. 写出“目标画像 + 假设 + 功能清单”。
2. 选择架构，列出文件树。
3. 读取对应参考，生成完整关键代码与配置。
4. 给出构建命令、关键偏移/特征、检测面矩阵与自测结果。
5. 若在真实环境执行了验证，写明实测数据；未验证的明确标注并给出验证步骤。
