# 架构总览 / Architecture Overview — Game Cheat Engineering

## 简体中文

### 技能包组成

| 模块 | 数量 | 职责 |
| --- | --- | --- |
| `SKILL.md` | 1 | 主控：30 秒路由表、八阶段工作流、硬规矩、核心数据流、交付契约、高频翻车点与资源索引 |
| `references/` | 9 章 | 目标侦察与 SDK、内存 / Hook / 注入、功能配方、分层隐蔽、内核与 DMA、移动端、稳定性 QA、反作弊画像、实战剧本 |
| `scripts/` | 4 个 | `pattern_scan.py`、`cheat_math.py`、`aim_sim.py`、`validate_skill.py`（全部仅标准库） |
| `templates/` | 10 个 | 外部 Overlay / 内部 DLL / WDM 驱动 / Frida / CMake / 配置 / 偏移表模板与说明 |
| 仓库配套 | — | `docs/`、`tests/check_repo.py`、`README.md`、许可证、安全 / 贡献 / 变更 / 代理约定、CI 与 Issue / PR 模板 |

### 工作流与路由

1. `SKILL.md` 先根据用户目标命中路由表，主流程始终按自身执行，再并行加载对应参考章节。
2. 八阶段依次产出：目标画像与功能清单 → 目标侦察（进程 / 模块 / BuildID / 引擎 / 反作弊）→ 架构选型 → 脚手架文件树 → 功能切片 → 分层隐蔽 → 稳定性 QA → 按交付契约输出 8 项内容。
3. `scripts/` 中的工具可作为实现前后自测与验证：`pattern_scan.py` 解析特征码与 PE 映射，`cheat_math.py` 与 `aim_sim.py` 校验数学与参数，`validate_skill.py` 做技能包总体校验。
4. `templates/` 仅提供可改起点；每个模板文件顶部或 `templates/README.md` 标明依赖与已知限制。

### 设计边界

- 仓库只提供方法论、占位模板与纯本地工具；不包含任何具体游戏的可用偏移、真实特征码、成品外挂、注入器或第三方源码。
- 所有偏移 / 特征码必须先在自有目标版本验证；反作弊结论随版本变化，不构成绕过承诺。
- C++ / C 模板发布前未编译，仅做静态审查；内核驱动 / DMA 属于高风险组件，需在隔离测试环境验证。
- `tests/check_repo.py` 与 CI 负责模板完整性、链接、JSON 与隐私扫描；脚本自测不访问网络或真实游戏进程。

## English

### Package composition

| Module | Count | Responsibility |
| --- | --- | --- |
| `SKILL.md` | 1 | Orchestrator: 30-second routing table, eight-stage workflow, hard rules, core data flow, delivery contract, pitfalls and resource index |
| `references/` | 9 chapters | Recon & SDK, memory / hooking / injection, feature recipes, layered stealth, kernel & DMA, mobile, stability QA, anti-cheat profiles, playbooks |
| `scripts/` | 4 | `pattern_scan.py`, `cheat_math.py`, `aim_sim.py`, `validate_skill.py` (standard library only) |
| `templates/` | 10 | External overlay / internal DLL / WDM driver / Frida / CMake / config / offsets templates plus build guide |
| Repo support | — | `docs/`, `tests/check_repo.py`, `README.md`, license, security / contributing / changelog / agent guides, CI and issue / PR templates |

### Workflow & routing

1. `SKILL.md` first matches the user's goal against its routing table; the main workflow always follows `SKILL.md`, loading matching reference chapters in parallel.
2. The eight stages produce: target profile & feature list → recon (process / modules / BuildID / engine / anti-cheat) → architecture choice → scaffold file tree → feature slices → layered stealth → stability QA → the eight-part delivery contract.
3. `scripts/` provides runnable checks before/after implementation: `pattern_scan.py` handles signatures and PE mapping, `cheat_math.py` and `aim_sim.py` validate math and tuning, and `validate_skill.py` validates the whole package.
4. `templates/` are editable starting points only; each template header or `templates/README.md` lists dependencies and known limitations.

### Design boundaries

- The repo ships methodology, placeholder templates and local tools only — no usable offsets for a specific game, no real signatures, no finished cheats, injectors or third-party source.
- Offsets / signatures must be validated on your own target build; anti-cheat notes change over time and are not bypass guarantees.
- C++ / C templates were not compiled before release, only statically reviewed; kernel drivers / DMA are high-risk and need an isolated test environment.
- `tests/check_repo.py` and CI cover template integrity, links, JSON and privacy scans; self-tests never touch the network or real game processes.
