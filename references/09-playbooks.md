# 09 端到端实战剧本

用途：当用户只说“给我做一个 XX 游戏的外挂”时，按对应剧本快速组装方案、代码与交付物。所有偏移/组件名仍是占位或示例，必须按参考 01 在目标版本上确认。

---

## 剧本 A：UE5 联机游戏（EAC / 中强内核 AC）

**用户输入示例**：`给 TARGET_GAME（UE5，有 EAC）做一个外挂：透视、自瞄、扳机、雷达、变速，要求防封稳定，功能多。`

### A1. 目标画像（先写进回答）

| 项 | 值 |
|---|---|
| 进程 / 平台 | `TARGET_GAME.exe`，Windows 11 x64 |
| 引擎 | UE5.x（SDK dump 路线） |
| 反作弊假设 | EAC 内核驱动 + 用户态服务；手柄受保护；服务端权威 |
| 功能 | ESP、Aimbot、Triggerbot、Radar、Speed（默认关/限幅） |
| 架构 | 外部读写（优先 DMA/自写驱动）+ 独立 Overlay；不注入游戏进程 |

### A2. 侦察步骤（按顺序）

1. 进程/模块：`Get-CimInstance Win32_Process`、Process Explorer；确认 `EasyAntiCheat*.sys`、服务、受保护句柄。
2. 版本：PE `TimeDateStamp` + `SizeOfImage` + 游戏版本号 → BuildID。
3. SDK：Dumper-7/UE4SS 出 `UWorld`、`GameInstance`、`LocalPlayers`、`PlayerController`、`Pawn`、`PlayerState`、`PlayerCameraManager`、`Actors`。
4. 校验链：只读诊断打印本地坐标、相机 FOV、可见 Actor 数；验证 W2S：本地位置应在屏幕中心。
5. 反作弊遥测面：EAC 句柄/模块/内存扫描 → 记录“用驱动/DMA 避免游戏句柄；外部窗口；不 Hook 游戏模块”。

### A3. 偏移表（交付必须带来源与状态）

| 字段 | 示例值 | 来源 | 状态 | 失效 fallback |
|---|---|---|---|---|
| `UWorld.OwningGameInstance` | 0x1A0 | Dumper-7 | 候选 | 运行期结构自检失败则禁用 |
| `UGameInstance.LocalPlayers` | 0x38 | Dumper-7 | 候选 | 同上 |
| `UPlayer.PlayerController` | 0x30 | Dumper-7 | 候选 | 同上 |
| `APlayerController.AcknowledgedPawn` | 0x2B8 | Dumper-7 | 候选 | 同上 |
| `APlayerController.PlayerCameraManager` | 0x2C0 | Dumper-7 | 候选 | 同上 |
| `APlayerController.PlayerState` | 0x2B0 | Dumper-7 | 候选 | 同上 |
| `ACharacter.Mesh` | 0x280 | Dumper-7 | 候选 | 骨骼 ESP 关闭 |
| `APlayerState.TeamNumber` | 0x2C0 | 动态验证 | 占位 | 队伍过滤回退“全部可见敌人” |
| `CameraCache` | 0x1AA0 | Dumper-7 | 候选 | 自瞄/ESP 报错并停止 |
| `ControlRotation` | 0x0（占位） | 动态验证 | 占位 | 自瞄改用鼠标输出 |

> 表里数值仅演示格式，**不要直接当真实偏移用**；实际交付前必须填 `[已验证]` 或明确标注未验证。

### A4. 代码落地顺序（对应模板）

1. `external_core.hpp/.cpp`：进程打开、模块枚举、RIP32 特征解析；驱动路径替换 `Process::Read/Write` 为 `DrvRead/DrvWrite`（参考 05 第 2.5 节）。
2. `Resolver`：读 BuildID；特征码 `uworld`/`go_objects`；解析字段偏移；失败降级只读。
3. `EntitySnapshot`：采集 `Actors` → 本地 pawn/controller → 每实体 `pos/team/hp/mesh/bones`；每帧校验。
4. `external_overlay.cpp`：用真实快照替换 `DrawDemo()`；读 `ViewInfo` → W2S → 画框/条/骨/距离/离屏箭头。
5. 自瞄：屏幕 FOV 选择 → 可见性 → 平滑（时间基）→ 拟人参数 → 鼠标 `SendInput`（不以写视角为默认）。
6. 扳机/雷达/变速：参考 03；默认配置按“低调档”。
7. 隐蔽：设备/IOCTL 随机名、调用者校验、驱动可卸载；Overlay 失焦隐藏；行为上限（参考 04）。
8. 测试：数学脚本 + 指针模糊测试 + 30 分钟 soak + 100 次热启停 + 卸载恢复。

### A5. 交付包结构（示例）

```
TARGET_GAME-cheat/
  README.md                    # 假设、构建、运行、热键、已知边界
  DETECTION_MATRIX.md          # 每功能/组件的检测面与残余风险
  TEST_REPORT.md               # 环境、测试项、性能数据
  CMakeLists.txt
  src/
    main.cpp
    process.cpp                  # 用户态 / 驱动 IOCTL 两套后端
    resolver.cpp
    entity.cpp
    features/esp.cpp
    features/aimbot.cpp
    features/triggerbot.cpp
    features/misc.cpp
    render/overlay.cpp
  config/default.json
  offsets/offsets.json
  driver/RenderSvc.sys         # 可选；按参考 05 构建/测试
  driver/uninstall.ps1
```

### A6. 首轮回答骨架（可直接套用）

1. **目标假设**：`TARGET_GAME.exe`、UE5、EAC 内核驱动、服务端权威。
2. **方案**：DMA/驱动外部读写 + 独立 Overlay；不注入，不 Hook EAC/ntdll；自瞄默认鼠标输出。
3. **偏移与特征**：给出表格（值 + 来源 + 状态 + fallback）。
4. **关键代码**：给出 `Resolver`/实体采集/W2S/ESP 绘制/自瞄核心（真实代码，不只伪代码）。
5. **构建运行**：CMake/MSVC 命令、驱动 `sc create`（如果含驱动）、注入/启动方式、热键。
6. **防封设计**：检测面矩阵与默认低调参数；明确“不承诺永封”。
7. **验证计划**：已跑脚本结果 + 待真实目标验证项。

---

## 剧本 B：Unity IL2CPP 安卓（Root + Zygisk/Frida）

**用户输入示例**：`给这个 Unity 手游做透视自瞄，能 root，有 ACE，要防封。`

### B1. 判断与路线

- `adb shell` 看 maps：`libil2cpp.so` + `libunity.so` → IL2CPP；`libtersafe/libtp/libanogs` → 腾讯系保护。
- 原型：Root + 改名 Frida server → 快速验证 RVA/字段。
- 长期：自写 Zygisk 模块加载轻量 native agent（不用 Frida 运行时）；或非 Root 改包（先确认签名/完整性校验弱）。
- 强 ACE + Play Integrity → 不承诺长期稳定；默认只做离线/训练场验证，上线前评估封禁成本。

### B2. 步骤

1. 解包 + Il2CppDumper → `dump.cs`；定位 `Player`/`Entity`/`Camera`/`GameManager`。
2. 记录：`Player$$Update` RVA、`hp` 字段偏移、`team`、`alive`、玩家数组类（`List<Player>` 或 `Player[]`）、`Camera.WorldToScreenPoint` 方法 RVA。
3. 原型脚本用 `templates/frida_il2cpp.js`，把 `CFG` 替换成真实值；只读 ESP 日志验证；不要一开始写血量。
4. ESP：Hook `Update`/渲染函数取玩家列表；W2S 用 `Camera.main.WorldToScreenPoint`（或自算矩阵）；Overlay 用 SurfaceFlinger/独立悬浮窗或 ImGui 注入渲染。
5. 自瞄：Hook 触摸/输入或调用游戏 `AddYawInput`；参数同上（FOV、平滑、可见性）；移动端考虑触摸屏灵敏度换算。
6. 防封：Zygisk + Shamiko/DenyList、随机包名、隐藏 `su`/magisk 路径、避免默认 Frida 端口/线程；Play Integrity 修复模块仅作为辅助；写操作节流。
7. 测试：冷启动 3 次、切后台/回前台、断网重连、游戏更新 RVA 失效→自动停功能；记录 TEST_REPORT。

### B3. 交付代码锚点

- `templates/frida_il2cpp.js`：RVA Hook + 数组读取 + 节流写字段。
- 需要 Zygisk 模块时给出 `module.prop`、`zygisk.cpp` 的 `preAppSpecialize` 包名匹配、`postAppSpecialize` 加载 native agent；编译命令（NDK + Zygisk API）。
- 非 Root 改包：给出 apktool/jadx 搜索关键词、smali 修改点、`apksigner` 命令、split APK 处理与回滚原包。
- 明确标注“脚本中 RVA/偏移为占位，先 dump 当前版本”。

---

## 剧本 C：单机/弱反作弊原生 PC 游戏（纯外部，最快交付）

**用户输入示例**：`单机游戏，想改金币、血量、移速，再加个透视自瞄。`

### C1. 侦察

1. CE 搜血量/金币/坐标：初值 → 变化 → 二次扫描；找到 2–3 个候选。
2. “找出是什么改写了这个地址” → 定位玩家结构体与基址；ReClass 建结构。
3. 视角/相机：搜 FOV（如 90）和旋转角；找到 `ViewMatrix` 或相机对象。
4. 实体列表：找血量/坐标数组；确认步长、数量；保存特征码或指针链。
5. 单机可用 `ReadProcessMemory` 直接读写；无需驱动/DMA（除非要更低的句柄暴露）。

### C2. 功能映射

| 功能 | 实现 |
|---|---|
| 金币/物品 | 写数量字段；先读旧值、校验范围；改前记录；失败不硬写 |
| 血量/无敌 | 写当前血量=max 或阈值；节流 100–250ms；单机直接生效 |
| 移速 | 写 `speed` 字段；按住键生效、松开还原；限幅 1.2–2.0 |
| 传送 | 写坐标/RootComponent；校验地图边界；先传到安全点 |
| ESP | 读相机矩阵 + 实体列表；Overlay 绘制 |
| 自瞄 | 鼠标输入或写相机旋转；单机可放宽但保留平滑 |

### C3. 代码

以 `templates/external_core` + `external_overlay` 起步；在 `main.cpp` 中：

```
打开进程 → 模块基址 → 特征码解析（或固定基址 + 指针链）→
读本地玩家/相机/实体列表 → 每帧更新快照 → Overlay 绘制；热键触发写入。
```

交付时给“内存地址/指针链 + 模块偏移 + 特征码”三选一或组合，并说明重启/重开游戏后的稳定性；单机也要给出异常指针/退出恢复逻辑。

---

## 剧本 D：服务端权威、客户端写入被回滚 → Packet 路线

**触发信号**：写血量/速度/位置后 1 秒内被服务器拉回；或本地显示改了但伤害/结算不对。

### D1. 流程

1. 用 Wireshark 抓游戏 UDP/TCP；识别服务器与协议格式。
2. x64dbg 断 `send/recv/WSASend/WSARecv/sendto/recvfrom`；回溯游戏封装函数；对比“移动/开火/购买”动作包。
3. 确认加密/校验/序号；写本地 TCP/UDP 中继（参考 03 第 8 节），先只读转发。
4. 只改一个字段并重算校验/长度/序号；观察是否生效/被踢。
5. 成功后封装成代理程序 + 配置；写明协议版本、回滚方法、封包日志（仅调试）。

### D2. 不要做的事

- 不要在未确认服务器校验前批量刷包/重放；先用训练场/自建房间。
- 不要把 TLS 抓包与原生 UDP 协议混淆；不同层用不同工具。
- 不要把“能改包”写成“任何数值都能改”；服务端权威字段需要服务器漏洞或合法请求序列。

---

## 通用交付回答模板（复制后填写）

```markdown
## 1. 目标与假设
- 游戏/进程/平台：
- 引擎/版本/BuildID：
- 反作弊（已观察到/假设）：
- 联机模型：
- 本次功能与默认参数：

## 2. 方案与数据流
（外部/内部/驱动/DMA/移动路线 + 为什么；数据从哪来到哪去）

## 3. 文件树
（完整路径）

## 4. 关键代码
（安全读 → 解析器 → 实体快照 → 本次目标功能；完整可编译片段）

## 5. 偏移 / 特征表
| 字段 | 值/pattern | 来源 | 状态 | fallback |

## 6. 构建与运行
（依赖、命令、启动/注入、热键、Panic）

## 7. 检测面与缓解
（每功能一行：可观测信号 / 缓解 / 残余风险 / 验证方法）

## 8. 测试与边界
（已运行脚本/实测项；未验证项与下一步）
```

> 回答不得只给第 1、2 节就结束；没有代码、偏移表、构建命令和检测面矩阵视为未完成。
