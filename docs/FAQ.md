# 常见问题 / FAQ — Game Cheat Engineering

## 简体中文

### Q：安装到 DSH 后技能列表没有出现？

确认目录为 `<dshHome>/skills/game-cheat-engineering/SKILL.md`（不是多套一层目录），frontmatter 含 `name: game-cheat-engineering` 与 `description`；然后新开 DSH 会话或等目录 watcher 刷新。

### Q：需要 `pip install` 或拉取额外依赖吗？

四个 Python 脚本只用标准库，不需要安装包；只需 Node.js 22+ 用于 Frida 语法检查。C++ / 内部 DLL / 驱动模板的依赖由你按 `templates/README.md` 自行获取。

### Q：为什么 C++ / C 模板没有直接编译？

发布环境没有 MSVC、WDK、ImGui 与 MinHook，因此模板只做了静态审查、关键符号与语法检查，属于“高质量起点”。首次使用请按模板 README 配置工具链并先在离线靶场测试。

### Q：模板里的偏移和特征码能直接用吗？

不能。所有偏移 / 特征码都是占位（`offsets.example.json` 的 `verified` 默认 `false`），必须用 `references/01` 的方法在当前游戏版本上验证；`SKILL.md` 也禁止编造偏移与反作弊结论。

### Q：`pattern_scan.py --self-test` 通过，但扫描真实进程没结果？

先确认 PID / 模块名与权限：实时扫描仅支持 Windows x64 + 64 位 Python（通常需管理员），可先 `--list-modules` 找模块；特征码需带通配符匹配当前版本，结果只是候选，需在运行期验证唯一性与有效性。

### Q：`validate_skill.py` 报 Node 检查失败？

Frida 模板语法检查需要系统 PATH 中有 Node.js；安装 Node.js 22+ 后重跑，或先手动 `node --check templates/frida_il2cpp.js` 确认。

### Q：`aim_sim.py` 怎么调参？

用 `--hz`、`--rate`、`--stop-px`、`--jitter-px`、`--reaction-median-ms` 调整模拟参数，查看收敛数、失败数、反应 / 移动 / 总时间与过冲统计；默认 `--self-test` 会跑 300 次基准并报告汇总。

### Q：这些内容可以在线游戏里用吗？

不可以用于破坏在线竞技公平性、绕过反作弊或违反游戏条款的行为。本仓库仅用于合法的软件工程学习、单机 / 离线测试与获授权的安全研究；请在自有环境验证并自行承担合规责任。

## English

### Q: The skill does not appear in DSH after installing.

Make sure the path is `<dshHome>/skills/game-cheat-engineering/SKILL.md` (no extra nesting) with `name: game-cheat-engineering` and `description` frontmatter; open a new DSH session or wait for the directory watcher.

### Q: Do I need `pip install` or extra dependencies?

The four Python scripts use the standard library only; Node.js 22+ is only needed for the Frida syntax check. C++ / internal DLL / driver template dependencies are fetched by you per `templates/README.md`.

### Q: Why were the C++ / C templates not compiled?

The release environment lacks MSVC, WDK, ImGui and MinHook, so templates received static review, symbol checks and syntax checks as a high-quality starting point. Configure the toolchain per the templates README and test in an offline lab first.

### Q: Can I use the offsets and signatures in the templates directly?

No. Every offset/signature is a placeholder (`verified` defaults to `false` in `offsets.example.json`) and must be validated for the current game build using `references/01`; `SKILL.md` also forbids guessing offsets or anti-cheat claims.

### Q: `pattern_scan.py --self-test` passes but scanning a live process finds nothing.

Check PID/module and privileges: live scanning supports Windows x64 with 64-bit Python (usually elevated); use `--list-modules` first. Signatures need wildcards matching the current build, and hits are only candidates that must be validated for uniqueness and validity at runtime.

### Q: `validate_skill.py` reports a Node check failure.

The Frida template syntax check needs Node.js on PATH; install Node.js 22+ and rerun, or verify manually with `node --check templates/frida_il2cpp.js`.

### Q: How do I tune `aim_sim.py`?

Adjust `--hz`, `--rate`, `--stop-px`, `--jitter-px` and `--reaction-median-ms` and inspect convergence/failure counts plus reaction/move/total/overshoot statistics; default `--self-test` runs a 300-trial baseline and summarizes results.

### Q: Can I use this in online games?

Do not use it to disrupt fair online competition, bypass anti-cheat or violate game terms. The repository is for lawful software-engineering learning, single-player / offline testing and authorized security research only; validate in your own environment and take responsibility for compliance.
