# game-cheat-engineering · 游戏外挂工程技能 / Game Cheat Engineering Skill

<p align="center">
  <img src="https://cdn.jsdelivr.net/gh/qiqi0126/game-cheat-engineering@main/assets/icon.png" alt="Game Cheat Engineering icon" width="180" height="180">
</p>

<p align="center">
  <strong>把游戏辅助开发变成可编译、可验证、可迭代、低检测面的工程交付：八阶段工作流、九章参考、模板与自检脚本。</strong><br>
  <strong>Turn game-assist development into a compilable, verifiable, iterable, low-detection-surface engineering workflow: eight stages, nine reference chapters, templates and self-test scripts.</strong>
</p>

<p align="center">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-2563EB.svg"></a>
  <a href="CHANGELOG.md"><img alt="Version: v1.0.0" src="https://img.shields.io/badge/version-v1.0.0-7C3AED.svg"></a>
  <a href="docs/ARCHITECTURE.md"><img alt="Platform: Windows / Android / iOS" src="https://img.shields.io/badge/platform-Windows%20%2F%20Android%20%2F%20iOS-0078D6.svg"></a>
  <a href="docs/ARCHITECTURE.md"><img alt="Runtime: Python 3.10+ / Node.js 22" src="https://img.shields.io/badge/runtime-Python%203.10%2B%20%2F%20Node.js%2022-5391FE.svg"></a>
  <a href="docs/ARCHITECTURE.md"><img alt="Stack: C++20 + Python + Frida" src="https://img.shields.io/badge/stack-C%2B%2B20%20%2B%20Python%20%2B%20Frida-512BD4.svg"></a>
  <a href="#文档索引"><img alt="Docs: Bilingual 中/EN" src="https://img.shields.io/badge/docs-Bilingual%20%E4%B8%AD%2FEN-10B981.svg"></a>
</p>

<p align="center">
  <a href="#简体中文">简体中文</a> · <a href="#english">English</a> · <a href="docs/ARCHITECTURE.md">架构 ARCHITECTURE.md</a> · <a href="docs/FAQ.md">常见问题 FAQ</a>
</p>

---

## 简体中文

### 项目简介

**game-cheat-engineering（游戏外挂工程技能）** 是一份面向 **DeepSeek Harness（DSH）** 的用户级技能包：把“做个外挂／辅助”从零散思路提升为**可编译、可验证、可迭代、低检测面**的工程交付。它定义八阶段工作流（目标画像 → 目标侦察 → 架构选型 → 脚手架 → 功能切片 → 分层隐蔽 → 稳定性 QA → 交付契约），并配套九章参考、四个可直接运行的 Python 工具与十个 C++/C / Frida / 配置 / 构建模板。

本仓库只包含技能文档、合成示例与方法论模板：**不包含任何具体游戏的可用偏移、真实特征码、成品外挂、注入器或第三方库源码**；`templates/offsets.example.json` 中的数值全部是示例占位，默认 `verified: false`。请仅在自有环境、单机 / 离线模式、获授权的安全研究或学习场景中使用，遵守游戏服务条款与所在地法律，不要用于破坏在线竞技公平性或绕过反作弊。

### 核心特性

- **八阶段工程工作流**：目标与功能清单、目标侦察、架构选型、脚手架、功能切片、分层隐蔽、稳定性 QA、交付契约；`SKILL.md` 规定每轮必须给出假设、数据流、文件树、关键代码、偏移 / 特征表、构建命令、检测面矩阵与自测边界。
- **九章系统参考**：`references/01` 目标侦察与 SDK、`02` 内存读写 / Hook / 注入、`03` ESP / 自瞄 / 扳机 / 雷达 / 杂项 / Packet 配方、`04` 分层隐蔽与检测面、`05` 内核驱动与 DMA、`06` 安卓 / 模拟器 / iOS、`07` 稳定性 QA 与交付、`08` 反作弊画像、`09` 端到端实战剧本。
- **四个 Python 工具（仅标准库）**：`pattern_scan.py`（文件与实时 Windows x64 进程特征码扫描、PE RVA、RIP-relative 解析）、`cheat_math.py`（W2S / 角度 / 平滑 / 预测 / 雷达 / 拟人数学与自测）、`aim_sim.py`（收敛 / 反应延迟 / 过冲模拟与调参）、`validate_skill.py`（技能结构、资源、JSON、语法、自测总校验）。
- **十个工程模板**：`CMakeLists.txt`、`external_core.hpp/.cpp`、`external_overlay.cpp`、`internal_dll.cpp`、`kernel_driver.c`、`frida_il2cpp.js`、`config.json`、`offsets.example.json` 与 `templates/README.md` 构建说明。
- **默认低调配置与显式边界**：`config.json` 默认仅开启低暴露功能（ESP 开，自瞄 / 扳机 / 写入默认关），所有偏移与反作弊结论必须标注 `[已验证]` / `[候选]` / `[占位]`，禁止承诺“百分百防封”。
- **可验证发布**：41 项技能校验、数学 / 扫描 / 自瞄模拟三项自测、Frida 脚本语法检查、JSON 解析与仓库级模板校验全部纳入 CI。

### 实测验证摘要

发布前验证记录（详见 [docs/TESTING.md](docs/TESTING.md)）：

| 检查 | 结果 |
| --- | --- |
| `python scripts/validate_skill.py` | ✅ **PASS**：`files=42 lines=8390 checks=41 failed=0` |
| `python scripts/cheat_math.py --self-test` | ✅ SELF-TEST PASS（覆盖投影、角度、平滑、预测、雷达、拟人抖动与反应延迟等数学项） |
| `python scripts/pattern_scan.py --self-test` | ✅ SELF-TEST PASS（通配符、半字节掩码、PE 头 / RVA / VA、RIP32 与文件扫描 8 项） |
| `python scripts/aim_sim.py --self-test` | ✅ AIM SIMULATION PASS：300/300 收敛，0 失败；总时间中位数 496.4 ms、p95 666.3 ms，过冲 0.0 px |
| `node --check templates/frida_il2cpp.js` | ✅ 退出码 0 |
| `config.json` / `offsets.example.json` JSON 解析 | ✅ 通过 |
| `python tests/check_repo.py` | ✅ 通过：模板 README 结构、必需文件、图标、链接、JSON 与隐私扫描 |
| C++ / C 模板编译与驱动加载 | ⏸ 发布环境无 MSVC / WDK / ImGui / MinHook，未实际编译或加载；仅做静态审查与接口检查（见测试边界） |

### 系统要求 / Requirements

- **操作系统**：Windows 10 / 11（实时进程扫描、C++ / 驱动模板、DSH 实际加载环境）；`cheat_math.py`、`aim_sim.py`、`validate_skill.py` 与 `pattern_scan.py` 的文件模式可在 macOS / Linux 上运行
- **Python**：3.10 或更高版本（仅标准库，无需 `pip install`；实时进程扫描需 64 位 Python）
- **Node.js**：22 或更高（仅用于 `node --check templates/frida_il2cpp.js` 与校验脚本的 Frida 语法检查）
- **C++ / 驱动模板**：Visual Studio 2022（MSVC x64）+ CMake + Windows SDK；内核驱动另需 WDK；内部 DLL 需自行拉取 ImGui 与 MinHook（模板不含其源码）
- **Android / iOS**：参考文档需要相应工具链（Frida、Il2CppDumper、adb、越狱 / 重签名工具等），仓库不附带这些工具或任何二进制

### 安装与启用

```powershell
# 直接克隆到 DSH 用户技能目录
git clone https://github.com/qiqi0126/game-cheat-engineering.git "$env:USERPROFILE\.dsh\skills\game-cheat-engineering"
```

或者只复制技能运行所需文件到 `<dshHome>/skills/game-cheat-engineering/`：

```powershell
New-Item -ItemType Directory -Force "$env:USERPROFILE\.dsh\skills\game-cheat-engineering" | Out-Null
Copy-Item -Recurse -Force ".\SKILL.md", ".\references", ".\scripts", ".\templates" "$env:USERPROFILE\.dsh\skills\game-cheat-engineering"
```

- DSH 要求目录直属 `<dshHome>/skills/<name>/SKILL.md`，名称为 kebab-case，frontmatter 包含 `name` 与 `description`；本包已满足。
- 复制后新开一个 DSH 会话（或等待宿主 watcher 刷新目录），技能列表会出现 `game-cheat-engineering`。
- 无需安装依赖；需要 Node.js 22+ 时再安装 Node。macOS / Linux 使用 `~/.dsh/skills/game-cheat-engineering` 即可。

### 快速开始

```powershell
# 1) 技能包总校验（结构 + 资源 + JSON + 语法 + 三项自测）
python scripts\validate_skill.py

# 2) 数学 / 特征码扫描 / 自瞄模拟独立自测
python scripts\cheat_math.py --self-test
python scripts\pattern_scan.py --self-test
python scripts\aim_sim.py --self-test

# 3) 文件特征码扫描（示例 pattern，按实际目标替换）
python scripts\pattern_scan.py --file C:\path\TARGET.exe --pattern "48 8B 05 ?? ?? ?? ?? 48 85 C0" --rip32 --disp-offset 3 --instr-len 7 --json

# 4) 实时进程模块扫描（管理员 + 64 位 Python；先列出模块）
python scripts\pattern_scan.py --pid 1234 --list-modules
python scripts\pattern_scan.py --pid 1234 --module TARGET.exe --pattern "48 8B 05 ?? ?? ?? ?? 48 85 C0"

# 5) 自瞄拟人参数模拟
python scripts\aim_sim.py --trials 500 --hz 144 --rate 8 --stop-px 2.0 --jitter-px 0.5

# 6) 仓库模板与隐私检查
python tests\check_repo.py
```

C++ 外部 Overlay、内部 DLL、内核驱动与 Frida 模板的构建说明见 [templates/README.md](templates/README.md)。所有模板都只是**可改起点**：偏移、特征码、设备名与配置均为占位，必须先在自有测试环境验证。

### 命令速览

| 命令 / 文件 | 作用 |
| --- | --- |
| `python scripts/validate_skill.py [--json]` | 技能结构、资源路径、JSON、Python 语法、Frida 语法与三项自测总校验 |
| `python scripts/cheat_math.py --self-test` | 投影 / 角度 / 平滑 / 预测 / 雷达 / 抖动等数学自测 |
| `python scripts/pattern_scan.py --file FILE --pattern "..." [--rip32 --disp-offset N --instr-len N] [--json]` | 扫描二进制文件，支持 `?` / `??` 通配符与半字节掩码、PE 文件偏移 → RVA |
| `python scripts/pattern_scan.py --pid PID [--module NAME] [--base / --size] [--list-modules]` | 实时扫描 Windows x64 进程（需管理员与 64 位 Python） |
| `python scripts/pattern_scan.py --self-test` | 扫描器 8 项内置测试 |
| `python scripts/aim_sim.py --self-test` | 自瞄收敛 / 反应 / 过冲自测（300 次） |
| `python scripts/aim_sim.py --trials N --hz HZ --rate R --stop-px P --jitter-px J [--json]` | 自定义参数模拟并输出统计 |
| `node --check templates/frida_il2cpp.js` | Frida 模板 JS 语法检查 |
| `python tests/check_repo.py` | 仓库模板完整性、链接、JSON 与隐私扫描（CI） |
| `templates/README.md` | 外部 Overlay / 内部 DLL / 驱动 / Frida 模板的构建、运行与限制 |

### 架构总览

`SKILL.md` 是主控入口：先做 30 秒路由表匹配，再按八阶段工作流要求读取对应 `references/` 章节并产出完整交付契约；`scripts/` 提供可运行的数学、扫描、模拟与自检工具；`templates/` 提供外外部 Overlay、内部 DLL、内核驱动、Frida 与配置模板。详细模块表、文件计数与安全边界见 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) 与 [SKILL.md](SKILL.md)。

### 安全与可靠性

- **仅限合法与授权场景**：请在自有设备、单机 / 离线游戏、自有测试环境或获得明确授权的安全研究中使用；遵守游戏服务条款、反作弊规则与所在地法律，不参与在线竞技作弊、账号盗用、恶意软件传播或绕过付费 / 授权机制。
- **方法论文档，不是成品**：仓库不包含任何具体游戏的可用偏移、真实特征码、成品外挂、注入器或第三方库源码；模板与偏移表全部为占位（`verified: false`），使用前必须在目标自有版本上验证。
- **无绝对免检测承诺**：反作弊持续升级，任何“百分百防封 / 永不被检测”都不现实；本技能明确要求给检测面矩阵、残余风险与验证步骤，而不是承诺结果。
- **高风险组件需隔离测试**：内核驱动 / DMA 可能导致蓝屏、设备丢失或系统不稳定；只在虚拟机快照或专用测试机验证，不要在主力工作机未备份时加载自写驱动。
- **本地脚本边界**：`pattern_scan.py` 实时模式只对用户指定 PID 做只读进程内存扫描；文件模式只读指定文件；脚本不联网、不上传数据、不含凭据。

### 目录结构

```text
game-cheat-engineering/
├── SKILL.md                     # 技能入口：路由、八阶段工作流、硬规矩、交付契约
├── references/                  # 9 章参考（01 目标侦察 … 09 实战剧本）
├── scripts/                     # 4 个 Python 工具（全部仅标准库）
│   ├── aim_sim.py
│   ├── cheat_math.py
│   ├── pattern_scan.py
│   └── validate_skill.py
├── templates/                   # 10 个模板与构建说明
│   ├── CMakeLists.txt · config.json · offsets.example.json
│   ├── external_core.hpp/.cpp · external_overlay.cpp
│   ├── internal_dll.cpp · kernel_driver.c · frida_il2cpp.js
│   └── README.md
├── tests/check_repo.py          # 仓库模板 / 链接 / 隐私检查（CI）
├── docs/                        # ARCHITECTURE.md / TESTING.md / FAQ.md
├── assets/icon.png              # README 图标（jsDelivr 引用）
├── .gitignore · .editorconfig · .gitattributes
├── .github/                     # CI、Issue / PR 模板
├── LICENSE · SECURITY.md · CONTRIBUTING.md · CHANGELOG.md · AGENTS.md
└── README.md
```

### 文档索引

| 文档 | 内容 |
| --- | --- |
| [SKILL.md](SKILL.md) | 技能入口：路由、八阶段流程、硬规矩、交付契约、翻车点与索引 |
| [references/01-target-recon-and-sdk.md](references/01-target-recon-and-sdk.md) | 目标画像、反作弊侦察、UE / Unity / 原生偏移链与 BuildID |
| [references/02-memory-hooking-and-injection.md](references/02-memory-hooking-and-injection.md) | 外部读写、Overlay、内部 DLL、Present Hook 与注入对比 |
| [references/03-feature-recipes.md](references/03-feature-recipes.md) | ESP / 自瞄 / 扳机 / 雷达 / 杂项 / 物品 / Packet 配方 |
| [references/04-stealth-and-anti-detection.md](references/04-stealth-and-anti-detection.md) | 五层隐蔽模型、检测面矩阵与行为配置 |
| [references/05-kernel-and-dma.md](references/05-kernel-and-dma.md) | WDM 驱动骨架、IOCTL、物理内存与 DMA / FPGA 流程 |
| [references/06-mobile-and-emulator.md](references/06-mobile-and-emulator.md) | 安卓侦察、Frida / IL2CPP、Zygisk、非 Root 改包、模拟器与 iOS |
| [references/07-stability-qa-and-delivery.md](references/07-stability-qa-and-delivery.md) | 构建、测试矩阵、性能预算、崩溃排查与发布清单 |
| [references/08-anti-cheat-profiles.md](references/08-anti-cheat-profiles.md) | 常见反作弊族画像与路线选择 |
| [references/09-playbooks.md](references/09-playbooks.md) | UE5 / 安卓 IL2CPP / 单机原生 / Packet 实战剧本 |
| [templates/README.md](templates/README.md) | 各模板依赖、构建命令与已知限制 |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · [docs/TESTING.md](docs/TESTING.md) · [docs/FAQ.md](docs/FAQ.md) | 架构、测试记录与常见问题 |
| [CHANGELOG.md](CHANGELOG.md) · [CONTRIBUTING.md](CONTRIBUTING.md) · [SECURITY.md](SECURITY.md) · [AGENTS.md](AGENTS.md) | 变更、贡献、安全与代理约定 |

### 开发与测试

```bash
python scripts/validate_skill.py
python scripts/cheat_math.py --self-test
python scripts/pattern_scan.py --self-test
python scripts/aim_sim.py --self-test
node --check templates/frida_il2cpp.js
python tests/check_repo.py
```

- 测试全部使用内置合成数据与自测，不连接任何游戏、进程或网络；实时进程扫描只在用户手动指定 `--pid` 时执行。
- 修改 `SKILL.md`、`references/`、`scripts/` 或 `templates/` 后必须运行 `validate_skill.py`，保持 `41` 项检查全部通过（当前基线为 `files=42 lines=8390`，改动文件后以校验器实际输出为准）。
- CI（`.github/workflows/ci.yml`）在 `windows-latest` + Python 3.12 + Node.js 22 上运行以上全部命令；C++ / C 模板因依赖 MSVC / WDK / 第三方库，不在 CI 中编译。

### 已知限制与注意事项

- **模板未实际编译**：发布环境无 MSVC / WDK / ImGui / MinHook，C++ / C 模板只做静态审查、关键符号检查与语法自检；首次使用请按 [templates/README.md](templates/README.md) 拉取依赖并编译、先在离线靶场测试。
- **全部偏移 / 特征码为占位**：`offsets.example.json` 默认 `verified: false`；真实偏移必须用 `SKILL.md` 要求的方法在当前游戏版本上验证。
- **反作弊结论会过期**：`references/08-anti-cheat-profiles.md` 只描述方法、路线与检测面，不构成对任何具体游戏 / 版本的绕过承诺。
- **实时扫描仅限 Windows x64**：`pattern_scan.py --pid` 需要 Windows、64 位 Python 与足够权限；文件模式跨平台。`validate_skill.py` 中的 Frida 语法检查需要 Node.js。
- **不附带第三方工具**：Frida、Il2CppDumper、ImGui、MinHook、WDK 等均由使用者自行从官方来源获取并遵守各自许可。
- **高风险操作**：内核驱动 / 注入 / 内存写入可能导致崩溃、蓝屏、封号或数据损坏；仅在虚拟机快照或专用测试机验证。

### 贡献与反馈

欢迎提交 Issue 与 Pull Request。请先阅读 [CONTRIBUTING.md](CONTRIBUTING.md) 与 [AGENTS.md](AGENTS.md)，保持中英文文档同步，使用合成 / 脱敏样本复现问题，不提交任何真实游戏偏移、成品外挂、注入器、第三方库源码或隐私数据。安全或滥用问题请走私密漏洞报告渠道。

### 许可证

本项目原创文本、脚本与模板采用 **MIT License** 开源，完整条款见 [LICENSE](LICENSE)。ImGui、MinHook、Frida 等第三方项目不随仓库分发，使用前请遵守各自许可证。

### 免责声明

本技能按“现状”提供，仅用于合法的软件工程学习、单机 / 离线环境测试与获授权的安全研究。它不鼓励也不支持破坏在线游戏公平性、绕过反作弊或侵犯他人权益的行为；使用者应自行确保遵守游戏服务条款、软件许可与所在地法律。因使用本仓库或其中的方法、模板与脚本造成的账号封禁、系统损坏、数据丢失、第三方索赔或其他后果，均由使用者自行承担。

---

## English

### Overview

**game-cheat-engineering** is a user-level skill package for **DeepSeek Harness (DSH)**. It turns ad-hoc game-assist experimentation into a **compilable, verifiable, iterable, low-detection-surface** engineering workflow. It defines an eight-stage process (target profile → recon → architecture choice → scaffold → feature slices → layered stealth → stability QA → delivery contract) together with nine reference chapters, four runnable Python tools and ten C++/C / Frida / config / build templates.

This repository ships skill documentation, synthetic examples and methodology templates only: **it contains no working offsets for any specific game, no real signatures, no finished cheat binaries, no injectors and no third-party library source**. Values in `templates/offsets.example.json` are placeholders with `verified: false` by default. Use it only in your own environment, single-player / offline modes, or authorized security research and learning, follow game terms and applicable laws, and never use it to disrupt fair online competition or bypass anti-cheat protections.

### Key Features

- **Eight-stage engineering workflow**: goals & feature list, recon, architecture choice, scaffold, feature slices, layered stealth, stability QA and delivery contract. `SKILL.md` requires assumptions, data flow, file tree, key code, offset/signature table, build commands, detection matrix and self-test boundaries in every response.
- **Nine reference chapters**: `01` target recon & SDK, `02` memory / hooking / injection, `03` ESP / aimbot / trigger / radar / misc / packet recipes, `04` layered stealth & detection surface, `05` kernel driver & DMA, `06` Android / emulator / iOS, `07` stability QA & delivery, `08` anti-cheat profiles, `09` end-to-end playbooks.
- **Four Python tools (standard library only)**: `pattern_scan.py` (signature scan for files and live Windows x64 processes, PE RVA, RIP-relative resolution), `cheat_math.py` (W2S / angles / smoothing / prediction / radar / humanization math with self-test), `aim_sim.py` (convergence / reaction delay / overshoot simulator and tuning harness), `validate_skill.py` (structure, resources, JSON, syntax and self-test validation).
- **Ten engineering templates**: `CMakeLists.txt`, `external_core.hpp/.cpp`, `external_overlay.cpp`, `internal_dll.cpp`, `kernel_driver.c`, `frida_il2cpp.js`, `config.json`, `offsets.example.json` and the `templates/README.md` build guide.
- **Low-profile defaults and explicit boundaries**: `config.json` enables only low-exposure features by default (ESP on; aimbot / trigger / writes off). Every offset or anti-cheat claim must be marked `[verified]` / `[candidate]` / `[placeholder]`, and absolute “undetectable” promises are forbidden.
- **Verifiable release**: 41 skill checks, three self-test suites (math / pattern scan / aim simulation), Frida script syntax check, JSON parsing and repository template checks all run in CI.

### Verified Test Summary

Pre-release verification record (see [docs/TESTING.md](docs/TESTING.md)):

| Check | Result |
| --- | --- |
| `python scripts/validate_skill.py` | ✅ **PASS**: `files=42 lines=8390 checks=41 failed=0` |
| `python scripts/cheat_math.py --self-test` | ✅ SELF-TEST PASS (projection, angles, smoothing, prediction, radar, jitter and reaction-delay math) |
| `python scripts/pattern_scan.py --self-test` | ✅ SELF-TEST PASS (8 items: wildcards, nibble masks, PE header / RVA / VA, RIP32 and file scanning) |
| `python scripts/aim_sim.py --self-test` | ✅ AIM SIMULATION PASS: 300/300 converged, 0 failed; total time median 496.4 ms, p95 666.3 ms, overshoot 0.0 px |
| `node --check templates/frida_il2cpp.js` | ✅ Exit code 0 |
| JSON parsing of `config.json` / `offsets.example.json` | ✅ Passed |
| `python tests/check_repo.py` | ✅ Passed: template README structure, required files, icon, links, JSON and privacy scan |
| C++ / C template build and driver loading | ⏸ No MSVC / WDK / ImGui / MinHook in the release environment; not compiled or loaded — static review and interface checks only (see test boundary) |

### 系统要求 / Requirements

- **OS**: Windows 10 / 11 for live process scanning, C++ / driver templates and DSH; `cheat_math.py`, `aim_sim.py`, `validate_skill.py` and `pattern_scan.py` file mode work on macOS / Linux
- **Python**: 3.10 or newer, standard library only (no `pip install`; live process scanning requires 64-bit Python)
- **Node.js**: 22 or newer, only for `node --check templates/frida_il2cpp.js` and the validator's Frida syntax check
- **C++ / driver templates**: Visual Studio 2022 (MSVC x64) + CMake + Windows SDK; WDK for the kernel driver; fetch ImGui and MinHook yourself for the internal DLL (source not bundled)
- **Android / iOS**: the reference chapters assume Frida, Il2CppDumper, adb, jailbreak / re-signing tools and similar; none of those tools or binaries are bundled

### Installation

```powershell
# Clone directly into the DSH user skill directory
git clone https://github.com/qiqi0126/game-cheat-engineering.git "$env:USERPROFILE\.dsh\skills\game-cheat-engineering"
```

Or copy only the files the skill needs into `<dshHome>/skills/game-cheat-engineering/`:

```powershell
New-Item -ItemType Directory -Force "$env:USERPROFILE\.dsh\skills\game-cheat-engineering" | Out-Null
Copy-Item -Recurse -Force ".\SKILL.md", ".\references", ".\scripts", ".\templates" "$env:USERPROFILE\.dsh\skills\game-cheat-engineering"
```

- DSH requires `<dshHome>/skills/<name>/SKILL.md` with a kebab-case name and `name` / `description` frontmatter; this package already complies.
- Open a new DSH session (or wait for the host watcher) and `game-cheat-engineering` appears in the skill list.
- No dependencies to install; install Node.js 22+ only if you need the Frida syntax check. On macOS / Linux use `~/.dsh/skills/game-cheat-engineering`.

### Quick Start

```powershell
# 1) Full skill validation (structure + resources + JSON + syntax + three self-tests)
python scripts\validate_skill.py

# 2) Individual math / pattern-scan / aim-simulation self-tests
python scripts\cheat_math.py --self-test
python scripts\pattern_scan.py --self-test
python scripts\aim_sim.py --self-test

# 3) File signature scan (example pattern; replace for your target)
python scripts\pattern_scan.py --file C:\path\TARGET.exe --pattern "48 8B 05 ?? ?? ?? ?? 48 85 C0" --rip32 --disp-offset 3 --instr-len 7 --json

# 4) Live process module scan (Administrator + 64-bit Python; list modules first)
python scripts\pattern_scan.py --pid 1234 --list-modules
python scripts\pattern_scan.py --pid 1234 --module TARGET.exe --pattern "48 8B 05 ?? ?? ?? ?? 48 85 C0"

# 5) Aim humanization tuning simulation
python scripts\aim_sim.py --trials 500 --hz 144 --rate 8 --stop-px 2.0 --jitter-px 0.5

# 6) Repository template and privacy checks
python tests\check_repo.py
```

Build steps for the C++ external overlay, internal DLL, kernel driver and Frida templates are in [templates/README.md](templates/README.md). Every template is a **starting point**: offsets, signatures, device names and config values are placeholders that must be verified in your own lab environment first.

### Command Overview

| Command / file | Purpose |
| --- | --- |
| `python scripts/validate_skill.py [--json]` | Full validation of structure, resource paths, JSON, Python syntax, Frida syntax and three self-tests |
| `python scripts/cheat_math.py --self-test` | Math self-test for projection / angles / smoothing / prediction / radar / jitter |
| `python scripts/pattern_scan.py --file FILE --pattern "..." [--rip32 --disp-offset N --instr-len N] [--json]` | Scan binary files with `?` / `??` wildcards and nibble masks; PE file-offset → RVA mapping |
| `pattern_scan.py --pid PID [--module NAME] [--base / --size] [--list-modules]` | Live Windows x64 process scan (Administrator + 64-bit Python) |
| `python scripts/pattern_scan.py --self-test` | 8 built-in scanner tests |
| `python scripts/aim_sim.py --self-test` | Aim convergence / reaction / overshoot self-test (300 trials) |
| `python scripts/aim_sim.py --trials N --hz HZ --rate R --stop-px P --jitter-px J [--json]` | Custom simulation with summary statistics |
| `node --check templates/frida_il2cpp.js` | Syntax check for the Frida template |
| `python tests/check_repo.py` | Repository template integrity, links, JSON and privacy checks (CI) |
| `templates/README.md` | Build, run and limitation notes for external overlay / internal DLL / driver / Frida templates |

### Architecture Overview

`SKILL.md` is the orchestrator: it matches a 30-second routing table, then drives the eight-stage workflow by loading the relevant `references/` chapters and requiring the complete delivery contract. `scripts/` supplies runnable math, scanning, simulation and validation tools; `templates/` supplies external overlay, internal DLL, kernel driver, Frida and config templates. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [SKILL.md](SKILL.md) for module tables, file counts and security boundaries.

### Security & Reliability

- **Lawful, authorized use only**: use in your own devices, single-player / offline games, your own lab or explicitly authorized security research. Follow game terms, anti-cheat rules and applicable laws; do not engage in online competitive cheating, account theft, malware distribution or bypassing payment / licensing controls.
- **Methodology, not a finished product**: the repo contains no working offsets for a specific game, no real signatures, no finished cheat binaries, injectors or third-party sources. Templates and offset tables are placeholders (`verified: false`) and must be validated against your own target version.
- **No absolute undetectability promise**: anti-cheat evolves continuously; “100% undetected” is unrealistic. The skill explicitly requires a detection matrix, residual risks and verification steps instead of guarantees.
- **High-risk components need isolation**: kernel drivers / DMA can cause blue screens, lost devices or instability. Test only in VM snapshots or dedicated lab machines, never on an unbacked primary workstation.
- **Local script boundaries**: `pattern_scan.py` live mode performs read-only memory scans on the PID you specify; file mode reads only the given file. Scripts make no network requests, upload nothing and contain no credentials.

### Repository Layout

```text
game-cheat-engineering/
├── SKILL.md                     # Skill entry: routing, eight-stage workflow, rules, delivery contract
├── references/                  # 9 reference chapters (01 recon … 09 playbooks)
├── scripts/                     # 4 Python tools (standard library only)
│   ├── aim_sim.py
│   ├── cheat_math.py
│   ├── pattern_scan.py
│   └── validate_skill.py
├── templates/                   # 10 templates and build guide
│   ├── CMakeLists.txt · config.json · offsets.example.json
│   ├── external_core.hpp/.cpp · external_overlay.cpp
│   ├── internal_dll.cpp · kernel_driver.c · frida_il2cpp.js
│   └── README.md
├── tests/check_repo.py          # Repo template / link / privacy checks (CI)
├── docs/                        # ARCHITECTURE.md / TESTING.md / FAQ.md
├── assets/icon.png              # README icon (served via jsDelivr)
├── .gitignore · .editorconfig · .gitattributes
├── .github/                     # CI, Issue / PR templates
├── LICENSE · SECURITY.md · CONTRIBUTING.md · CHANGELOG.md · AGENTS.md
└── README.md
```

### Documentation Index

| Document | Contents |
| --- | --- |
| [SKILL.md](SKILL.md) | Skill entry: routing, eight-stage workflow, hard rules, delivery contract, pitfalls and index |
| [references/01-target-recon-and-sdk.md](references/01-target-recon-and-sdk.md) | Target profile, anti-cheat recon, UE / Unity / native offset chains and BuildID |
| [references/02-memory-hooking-and-injection.md](references/02-memory-hooking-and-injection.md) | External read/write, overlay, internal DLL, Present hook and injection comparison |
| [references/03-feature-recipes.md](references/03-feature-recipes.md) | ESP / aimbot / trigger / radar / misc / items / packet recipes |
| [references/04-stealth-and-anti-detection.md](references/04-stealth-and-anti-detection.md) | Five-layer stealth model, detection matrix and behavior tuning |
| [references/05-kernel-and-dma.md](references/05-kernel-and-dma.md) | WDM driver skeleton, IOCTL, physical memory and DMA / FPGA workflow |
| [references/06-mobile-and-emulator.md](references/06-mobile-and-emulator.md) | Android recon, Frida / IL2CPP, Zygisk, non-root patching, emulators and iOS |
| [references/07-stability-qa-and-delivery.md](references/07-stability-qa-and-delivery.md) | Build, test matrix, performance budgets, crash triage and release checklist |
| [references/08-anti-cheat-profiles.md](references/08-anti-cheat-profiles.md) | Common anti-cheat family profiles and route selection |
| [references/09-playbooks.md](references/09-playbooks.md) | UE5 / Android IL2CPP / native single-player / packet playbooks |
| [templates/README.md](templates/README.md) | Dependencies, build commands and known limitations per template |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · [docs/TESTING.md](docs/TESTING.md) · [docs/FAQ.md](docs/FAQ.md) | Architecture, testing records and FAQ |
| [CHANGELOG.md](CHANGELOG.md) · [CONTRIBUTING.md](CONTRIBUTING.md) · [SECURITY.md](SECURITY.md) · [AGENTS.md](AGENTS.md) | Changelog, contributing, security and agent conventions |

### Development & Testing

```bash
python scripts/validate_skill.py
python scripts/cheat_math.py --self-test
python scripts/pattern_scan.py --self-test
python scripts/aim_sim.py --self-test
node --check templates/frida_il2cpp.js
python tests/check_repo.py
```

- Tests use built-in synthetic data and self-tests only — no game, process or network access; live process scanning runs only when you explicitly pass `--pid`.
- After changing `SKILL.md`, `references/`, `scripts/` or `templates/`, run `validate_skill.py` and keep all `41` checks passing (current baseline is `files=42 lines=8390`; update the docs when file/line counts change).
- CI (`.github/workflows/ci.yml`) runs all commands above on `windows-latest` with Python 3.12 and Node.js 22; C++ / C templates are not compiled in CI because they need MSVC / WDK and third-party libraries.

### Known Limitations

- **Templates are not compiled here**: the release environment lacks MSVC / WDK / ImGui / MinHook, so C++ / C templates received static review, symbol checks and syntax self-tests only. Fetch dependencies and build them via [templates/README.md](templates/README.md), and test in an offline lab first.
- **All offsets / signatures are placeholders**: `offsets.example.json` defaults to `verified: false`; real offsets must be validated against the current game build using the methods required by `SKILL.md`.
- **Anti-cheat notes go stale**: `references/08-anti-cheat-profiles.md` describes methods, routes and detection surfaces — it is not a bypass guarantee for any specific game or build.
- **Live scanning is Windows x64 only**: `pattern_scan.py --pid` needs Windows, 64-bit Python and sufficient privileges; file mode is cross-platform. The Frida syntax check inside `validate_skill.py` needs Node.js.
- **No third-party tools bundled**: Frida, Il2CppDumper, ImGui, MinHook, WDK and similar tools must be obtained from official sources under their own licenses.
- **High-risk operations**: kernel drivers / injection / memory writes can cause crashes, blue screens, bans or data corruption; validate only in VM snapshots or dedicated test machines.

### Contributing & Feedback

Issues and Pull Requests are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) and [AGENTS.md](AGENTS.md) first, keep Chinese and English docs in sync, reproduce with synthetic or redacted samples, and never submit real game offsets, finished cheat binaries, injectors, third-party source or private data. Report security or abuse issues privately.

### License

Original text, scripts and templates in this repository are released under the **MIT License**; see [LICENSE](LICENSE). Third-party projects such as ImGui, MinHook and Frida are not redistributed here — follow their own licenses when using them.

### Disclaimer

This skill is provided “as is” for lawful software-engineering learning, single-player / offline testing and authorized security research only. It neither encourages nor supports disrupting fair online play, bypassing anti-cheat or infringing others' rights; users must comply with game terms, software licenses and applicable laws. Any account bans, system damage, data loss, third-party claims or other consequences from using this repository, its methods, templates or scripts are the user's responsibility.
