# 08 反作弊画像与路线选择

> 反作弊每周更新，下列组件名/行为是**画像与起点**，不是当前版本的保证。开工前必须按参考 01 在目标机重新侦察，更新结论。

---

## 1. 强度与路线速查

| 反作弊族 | 常见组件（以实测为准） | 层级 | 相对难度 | 现实路线 |
|---|---|---|---|---|
| 无/弱用户态 | 仅进程名/简单窗口/API 检测 | 用户态 | 低 | 外部读写 + Overlay；内部 DLL 也可 |
| nProtect GameGuard | `GameMon.des`、`npggsvc`、`GameGuard` 相关驱动 | 用户态 + 内核 | 中 | 外部 + 驱动；老版本可内部；注意反调试/窗口检测 |
| XignCode3 | `x3.xem`、`XignCode` 服务/驱动 | 用户态为主 | 中 | 驱动读写 + 外部 Overlay；内部需避开完整性校验 |
| EAC | `EasyAntiCheat.sys`/`EasyAntiCheat_EOS.sys`、`EasyAntiCheat.exe`/服务 | 内核 + 用户态 | 中高 | DMA 或隐藏驱动 + 外部 Overlay；内部手动映射易检测 |
| BattlEye | `BEService.exe`、`BEDaisy.sys`、`BEClient*.dll` | 内核 + 用户态 | 中高 | 同 EAC；DMA/驱动；内部风险高 |
| ACE（PC） | `ACE-BASE.sys`、`ACE-Guard`/`ACE-Base` 服务、`SGuard` 等 | 内核 + 用户态 + 云端 | 高 | 驱动/DMA；外部视觉；内部需大量对抗 |
| TP（TenProtect） | `TenProtect`/`TPHelper`、`tp_*.sys`、`TenSafe` 等 | 内核 + 用户态 | 高 | 驱动/DMA；按游戏具体版本验证 |
| Ricochet | `randgrid.sys`、`Ricochet` 服务 | 内核 + 服务端 | 高 | DMA/内核；行为层与服务器统计同样重要 |
| FACEIT AC | `faceitac.sys`、`FACEITAntiCheat` 服务 | 内核 + 启动前检查 | 很高 | DMA（有反 DMA 检测）/硬件；内部基本不现实 |
| Vanguard | `vgk.sys`、`vgc.exe`、开机自启 | 内核（boot-start）+ 云 | 极高 | 第二机 DMA/定制硬件；不建议在主力机反复试内部 DLL |
| 手游 ACE/TP 系 | `libtersafe*.so`、`libtp*.so`、`libanogs.so`、`libtss*.so` | 用户态 + 内核（root）+ 服务端 | 中高 | Zygisk 定制 Agent / 非 Root 改包（弱校验）；Play Integrity 等 |
| 手游弱校验 | 无强反作弊/只签名校验 | 用户态 | 低 | 改包/Frida/内存修改 |
| iOS 强校验 | 越狱检测 + App Attest/DeviceCheck + 服务端 | 用户态 + 服务端 | 高 | 越狱 + Frida 原型；侧载/重签名，难长期 |

**选择原则**：先看“游戏进程句柄能不能开、AC 有没有内核驱动、是否强制 Secure Boot/TPM、是否 boot-start、是否检测 DMA/VM”，再决定方案。不要因为 EAC 名字就认定某个具体绕过有效。

---

## 2. 各族画像

### 2.1 Easy Anti-Cheat（EAC）

- **组件**：`EasyAntiCheat_EOS.sys`/`EasyAntiCheat.sys` 内核驱动，`EasyAntiCheat.exe`/服务；部分游戏使用 EOS 版本。启动时可能要求重启或先启动服务。
- **检测面**：受保护的游戏进程句柄、模块列表、内存扫描（已知外挂特征/字符串）、代码完整性（游戏与系统模块）、驱动黑名单、心跳超时、截图、HWID 封禁、部分游戏有反调试/反 VM。
- **路线**：
  - 视觉/自瞄：DMA（第二机）最干净；或外部 UI + 自写内核驱动读写（不把游戏句柄暴露给用户态）。
  - 内部：手动映射 + 最小 Hook 有可能在低强度游戏上存活，但 EAC 的内存/模块/线程扫描更新快，默认不推荐作为长期方案。
  - 不要 Hook `EasyAntiCheat` 自身模块或 `ntdll` 热点；不要试图结束/暂停 EAC 服务（会立即异常/踢出）。
- **注意**：EAC 有“受保护进程”时 `OpenProcess` 直接失败；先验证句柄。EOS 与旧版驱动名不同，以 `driverquery`/模块为准。

### 2.2 BattlEye（BE）

- **组件**：`BEService.exe`、`BEDaisy.sys`、`BEClient*.dll`；服务随游戏启动。
- **检测面**：与 EAC 类似，内核驱动 + 模块/内存/完整性扫描 + HWID；BE 以快速封禁和严格内存扫描著称，部分游戏用 BE 的 “BattlEye Shield”/沙盒。
- **路线**：DMA 或隐藏驱动；外部 Overlay。内部 DLL 即使手动映射也容易被线程/内存扫描抓到；如果要内部，至少避免新线程和公开特征，但不要承诺稳定。
- **注意**：BE 可能扫描其他进程/窗口/驱动；测试机上的调试器、CE、公开映射器都会增加被标记概率。

### 2.3 Riot Vanguard

- **组件**：`vgk.sys`（boot-start 内核驱动）、`vgc.exe`（用户态服务/托盘）；安装后要求重启，常驻。
- **检测面**：内核级、启动早期加载；阻止易受攻击驱动加载；检查 Secure Boot/TPM 2.0（Win11 要求）；强反调试/反 VM/反 DMA 研究；服务端配合。
- **路线**：只在第二台机器上用 DMA/外部硬件，且需要合适固件（IOMMU/VT-d 设置、Thunderbolt 支持、设备伪装）；或在测试环境研究 hypervisor/内核方案。内部 DLL、公共驱动映射、改系统模块基本是快速封禁/蓝屏路线。
- **注意**：Vanguard 在开机即运行，测试机若装了 Vanguard，任何调试器/测试签名/未知驱动都可能触发；不要把它和“通用 EAC 绕过”混用。没有公开可靠的“一键绕过”，不要向用户承诺。

### 2.4 ACE（Anti-Cheat Expert，腾讯）

- **PC 组件**：`ACE-BASE.sys`、`ACE-Guard`/`ACE-Base` 服务、`SGuard` 等（不同游戏/年份有差异）；内核 + 用户态 + 腾讯云安全。
- **检测面**：内核驱动枚举、游戏进程保护、模块/内存扫描、调试器/虚拟机检测、驱动黑名单、异常行为云端判定；部分模式有“安全区/加固模式”，打开后句柄/驱动会被进一步限制。
- **路线**：
  - 外部 + 自写驱动 / DMA；Overlay 独立窗口；不要用公开映射器固定特征。
  - 内部手动映射仅在低强度游戏/非加固模式可尝试；加固模式下优先 DMA。
  - 驱动要处理设备名/IOCTL 随机化与调用者校验；注意 ACE 可能枚举所有驱动对象/设备。
- **注意**：ACE 对“调试器/CE/IDA 动态调试”很敏感，静态分析用 IDA，动态只在无 ACE 的离线副本或 VM 里做。

### 2.5 TP（TenProtect，腾讯）

- **组件**：`TenProtect`、`TPHelper`、`tp_*.sys`、`TenSafe` 等；具体随游戏不同。
- **检测面**：内核驱动 + 用户态守护 + 内存扫描 + 反调试 + 完整性校验；老游戏可能较弱、新游戏接近 ACE。
- **路线**：先看有没有 `*.sys`/服务；没有内核保护的旧游戏可外部读写 + Overlay；有内核时按 ACE 处理（驱动/DMA）。内部 Hook 要避开 TP 会校验的模块与函数。
- **注意**：腾讯系不同游戏差异很大（DNF/CF/跨端项目不同），不要按一个模板通吃；以实测模块/服务为准。

### 2.6 nProtect GameGuard / XignCode3

- **GameGuard**：`GameMon.des`、`npggsvc`、`GameGuard.des`，历史上以用户态反调试、窗口枚举、简单内存扫描为主；部分新版带内核驱动。
- **XignCode3**：`x3.xem`、`XignCode` 服务/驱动；用户态 Hook/完整性 + 反 VM。
- **路线**：老版本外部读写 + Overlay 即可；遇到内核驱动时用自写驱动/DMA。内部 DLL 通常会被完整性/模块扫描发现；用对象 vtable/数据读写而非大幅 Hook。
- **注意**：老 AC 也可能通过行为封禁；不要把“过检测”当作“不会封”。

### 2.7 Ricochet（Call of Duty 系列）

- **组件**：`randgrid.sys` 内核驱动、`Ricochet` 服务/用户态组件；内核级 + 服务端遥测。
- **路线**：DMA/隐藏驱动；外部视觉；服务端统计（命中率、回放）同样关键。内部 DLL 风险高。
- **注意**：某些模式强制开启内核驱动与安全启动；先确认游戏模式/平台（Steam/Battle.net）要求。

### 2.8 FACEIT / ESEA 类竞技平台

- **组件**：`faceitac.sys` 等内核驱动；启动前系统检查（Secure Boot、VM、调试、可疑驱动）。
- **路线**：DMA（平台有反 DMA 研究，未必稳定）+ 独立硬件/第二机；内部基本不可行。对普通用户不要承诺；若目标只是离线/自建对局，另行评估。
- **注意**：平台封禁通常是 HWID + 账号 + 支付关联；硬件虚拟机/云机也有额外风控。

### 2.9 手游反作弊

- **腾讯 ACE/TP 移动端**：`libtersafe*.so`、`libtp*.so`、`libanogs.so`、`libtss*.so` 等；用户态检测（root/Frida/模拟器/注入/内存扫描）+ 部分内核模块 + 云端。路线：Root + Zygisk 定制 Agent / 非 Root 改包（只对弱校验有效）；Play Integrity 与风控会提高难度。
- **网易/其他**：`libnesec.so` 等自研保护 + 反调试；同样先看 maps 与导出符号。
- **Unity/il2cpp 混淆**：metadata 加密、字段名混淆、方法内联/控制流平坦化；Il2CppDumper 可能失败，此时用运行期 API 反射或 Frida 原生扫描；实在不行换游戏/降低目标。
- **Protobuf/HTTP API 校验**：客户端改包对服务器权威数值无效，需走 Packet 路线。

### 2.10 iOS

- 越狱检测（文件/URL scheme/fork/ptrace/dyld image）+ App Attest/DeviceCheck + 服务端校验；重签名 IPA 的签名链/TeamID 也会被检测。
- 路线：越狱 + Frida 做原型；非越狱侧载改包适合弱校验单机；强校验在线游戏没有低成本稳定方案。

---

## 3. 按强度选方案（决策树）

```
有内核驱动 / 句柄受保护？
├─ 否 → 外部用户态读写 + Overlay 是否被句柄枚举/扫描？
│        ├─ 可接受 → 快速交付（离线/弱 AC）
│        └─ 不可接受 → 自写驱动 或 DMA（看预算/环境）
└─ 是 → 是否能加载自签/测试驱动？
         ├─ 能（自有机/测试环境）→ 自写驱动 + 外部 Overlay；先过蓝屏/卸载测试
         └─ 否/强 boot-start AC（Vanguard/FACEIT 级）→ DMA 第二机或放弃该目标
```

**功能与隐蔽的取舍**：

- 只做 ESP/雷达：外部 + DMA/驱动即可，收益最高、暴露最小。
- 要自瞄：外部鼠标输入（拟人）通常比写视角内存更不易被统计；内部写视角需行为护栏。
- 要内部调用/改数据：内部手动映射 + 驱动；每个 Hook 都要有存在理由。
- 要无敌/刷物：先确认服务端权威；否则改 Packet 或换目标，不要硬做。

---

## 4. 反作弊更新后的复核清单

- [ ] 服务/驱动有没有新增/改名/换签名？`sc query`、`driverquery`、签名者。
- [ ] 游戏模块 `.text` 是否变大/新增保护模块？重跑特征码。
- [ ] `OpenProcess` 权限是否被拒？受保护句柄／对象回调是否变化。
- [ ] 旧 Hook 点是否被校验/崩溃？在测试机重跑启用/卸载 100 次。
- [ ] 是否有新的窗口/进程枚举行为？用 API Monitor/Process Monitor 观察（测试机）。
- [ ] 是否开始检测 DMA/VM/调试寄存器？换真机/第二机验证。
- [ ] 服务端是否开始回滚某类写值（速度/血量/位置）？训练场测试并记录。
- [ ] 更新 `DETECTION_MATRIX.md` 与 offset DB 的 BuildID；旧版本不要复用“已验证”标记。

---

## 5. 给 AI 的回答约束

- 提到具体 AC 时，先说明“需要以目标机实测的模块/服务为准”，再给路线；不要把别的 AC 的绕过直接套用。
- 不要把“隐藏驱动/手动映射/直调 syscall”说成“不会被检测”；给出它们各自的可观测信号。
- 对 Vanguard/FACEIT 级别，直说内部方案不现实、推荐 DMA/第二机或放弃；不要生成“通用绕过一键工具”。
- 涉及 HWID 封禁时，讲清多源指纹交叉校验与稳定性代价；不要提供骗局式“解封/内部渠道”。
