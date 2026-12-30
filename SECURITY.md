# Security Policy · 安全策略

## 支持范围 / Supported versions

| 版本 / Version | 支持 / Supported |
| --- | --- |
| 1.0.0（最新 / latest） | ✅ |
| 更早版本 / Older versions | ❌ |

## 安全模型 / Security model

本仓库只包含本地技能文档、标准库 Python 工具与模板源码：不联网、不采集遥测、不包含凭据或第三方库源码；`pattern_scan.py` 文件模式只读指定文件，实时模式仅在用户显式传入 `--pid` 时以只读方式扫描指定 Windows x64 进程。所有偏移、特征码与反作弊结论均为占位或方法论参考，`offsets.example.json` 默认 `verified: false`。内核驱动 / DMA / 注入属于高风险操作，必须在自有虚拟机快照或专用测试机验证并遵守法律与游戏条款。

This repository contains local skill documentation, standard-library Python tools and template sources only: no network calls, telemetry, credentials or bundled third-party source. `pattern_scan.py` reads only the specified file in file mode, and in live mode performs a read-only scan of the specified Windows x64 process only when the user passes `--pid`. All offsets, signatures and anti-cheat statements are placeholders or methodology; `offsets.example.json` defaults to `verified: false`. Kernel drivers / DMA / injection are high-risk and must be validated in your own VM snapshot or dedicated lab machine in compliance with laws and game terms.

## 报告漏洞 / Reporting a vulnerability

请使用 GitHub 的私密漏洞报告渠道（Security → Report a vulnerability），不要为安全问题开公开 Issue，也不要在 Issue 中粘贴真实凭据、主机地址、个人路径或私有数据。

Please use GitHub private vulnerability reporting (Security → Report a vulnerability). Do not open a public issue for security problems and never paste real credentials, host addresses, personal paths or private data into an issue.

请尽量包含：受影响版本、复现步骤、影响范围、最小化脱敏后的证据，以及你希望的修复方向。

Include the affected version, reproduction steps, impact, minimized redacted evidence and any suggested fix.

## 不在范围内的内容 / Out of scope

- 需要已失陷的本机、管理员权限或恶意第三方组件才能触发的场景 / Scenarios that require an already-compromised machine, admin access or malicious third-party components
- 社会工程、物理访问或第三方软件自身漏洞 / Social engineering, physical access or vulnerabilities in third-party software
- 未按 README 提示配置或未备份导致的误操作 / Misuse caused by ignoring README guidance or skipping backups
