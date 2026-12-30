# 测试与验证 / Testing & Verification — Game Cheat Engineering

## 简体中文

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

### 测试边界

自动测试只使用内置合成数据与临时文件，不连接任何游戏进程或网络；`pattern_scan.py --self-test` 只测解析与 PE 映射，不执行实时进程扫描。`validate_skill.py` 覆盖 42 个仓库文件、41 项检查与三项自测；`tests/check_repo.py` 覆盖仓库模板、链接、JSON 与隐私检查。C++ / C 模板因发布环境缺少 MSVC / WDK / ImGui / MinHook 未实际编译或加载；内核驱动 / 注入 / 内存写入未在真机执行。CI 在 windows-latest 上重跑全部脚本检查。

### 复现命令

```bash
python scripts/validate_skill.py
python scripts/cheat_math.py --self-test
python scripts/pattern_scan.py --self-test
python scripts/aim_sim.py --self-test
python tests/check_repo.py
```

## English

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

### Test boundary

Automated tests use built-in synthetic data and temporary files only; they never touch real game processes or the network. `pattern_scan.py --self-test` tests parsing and PE mapping without live process scanning. `validate_skill.py` covers 42 repository files, 41 checks and three self-tests; `tests/check_repo.py` covers repository templates, links, JSON and privacy. C++ / C templates were not compiled or loaded because the release environment lacks MSVC / WDK / ImGui / MinHook; kernel drivers / injection / memory writes were not executed on a host. CI re-runs all script checks on windows-latest.

### Reproduce

```bash
python scripts/validate_skill.py
python scripts/cheat_math.py --self-test
python scripts/pattern_scan.py --self-test
python scripts/aim_sim.py --self-test
python tests/check_repo.py
```
