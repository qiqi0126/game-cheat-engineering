#!/usr/bin/env python3
"""Repository-level checks for game-cheat-engineering (template, links, JSON, privacy)."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = [
    "README.md", "LICENSE", "SECURITY.md", "CONTRIBUTING.md", "CHANGELOG.md", "AGENTS.md",
    ".editorconfig", ".gitattributes", ".gitignore", "SKILL.md", "assets/icon.png",
    "docs/ARCHITECTURE.md", "docs/TESTING.md", "docs/FAQ.md",
    ".github/workflows/ci.yml", ".github/PULL_REQUEST_TEMPLATE.md",
    ".github/ISSUE_TEMPLATE/bug_report.md", ".github/ISSUE_TEMPLATE/feature_request.md",
    "scripts/aim_sim.py", "scripts/cheat_math.py", "scripts/pattern_scan.py", "scripts/validate_skill.py",
    "templates/CMakeLists.txt", "templates/README.md", "templates/config.json",
    "templates/offsets.example.json", "templates/frida_il2cpp.js", "templates/external_core.hpp",
    "templates/external_core.cpp", "templates/external_overlay.cpp", "templates/internal_dll.cpp",
    "templates/kernel_driver.c", "tests/check_repo.py",
]
REFS = [
    "01-target-recon-and-sdk.md", "02-memory-hooking-and-injection.md", "03-feature-recipes.md",
    "04-stealth-and-anti-detection.md", "05-kernel-and-dma.md", "06-mobile-and-emulator.md",
    "07-stability-qa-and-delivery.md", "08-anti-cheat-profiles.md", "09-playbooks.md",
]
HEAD_CN = ["项目简介", "核心特性", "实测验证摘要", "系统要求 / Requirements", "安装与启用", "快速开始", "命令速览", "架构总览", "安全与可靠性", "目录结构", "文档索引", "开发与测试", "已知限制与注意事项", "贡献与反馈", "许可证", "免责声明"]
HEAD_EN = ["Overview", "Key Features", "Verified Test Summary", "系统要求 / Requirements", "Installation", "Quick Start", "Command Overview", "Architecture Overview", "Security & Reliability", "Repository Layout", "Documentation Index", "Development & Testing", "Known Limitations", "Contributing & Feedback", "License", "Disclaimer"]

def main() -> int:
    errors = []
    for rel in REQUIRED + [f"references/{r}" for r in REFS]:
        p = ROOT / rel
        if not p.is_file() or p.stat().st_size == 0:
            errors.append(f"missing or empty: {rel}")
    text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.S)
    if not m or "name: game-cheat-engineering" not in m.group(1):
        errors.append("SKILL.md frontmatter name missing")
    for jf in ("config.json", "offsets.example.json"):
        try:
            json.loads((ROOT / "templates" / jf).read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"invalid JSON in templates/{jf}: {exc}")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    if "## 简体中文" not in readme or "## English" not in readme:
        errors.append("README missing bilingual sections")
    else:
        cn = readme.split("## 简体中文", 1)[1].split("## English", 1)[0]
        en = readme.split("## English", 1)[1]
        h_cn = re.findall(r"^### (.+)$", cn, re.M)
        h_en = re.findall(r"^### (.+)$", en, re.M)
        if h_cn != HEAD_CN:
            errors.append(f"Chinese README headings mismatch: {h_cn}")
        if h_en != HEAD_EN:
            errors.append(f"English README headings mismatch: {h_en}")
    if "https://cdn.jsdelivr.net/gh/qiqi0126/game-cheat-engineering@main/assets/icon.png" not in readme:
        errors.append("README jsDelivr icon URL missing")
    colors = [c.upper() for c in re.findall(r"https://img\.shields\.io/badge/[^\"'`]+?-([0-9A-Fa-f]{6})\.svg", readme)]
    if colors != ["2563EB", "7C3AED", "0078D6", "5391FE", "512BD4", "10B981"]:
        errors.append(f"badge colour order mismatch: {colors}")
    for link in re.findall(r"\[[^\]]*\]\(([^)]+)\)", readme):
        if link.startswith(("http://", "https://", "#")):
            continue
        target = link.split("#")[0]
        if target and not (ROOT / target).exists():
            errors.append(f"README link missing target: {link}")
    # Privacy: local account names or personal absolute paths must not appear.
    bad_patterns = [
        re.compile(r"/home/[A-Za-z0-9_-]+"),
        re.compile(r"C:[\\/]Users[\\/]", re.I),
        re.compile(r"ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9]{20,}"),
    ]
    for p in ROOT.rglob("*"):
        if not p.is_file() or p.suffix.lower() in {".png", ".zip"}:
            continue
        if ".git" in p.parts:
            continue
        try:
            t = p.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for pat in bad_patterns:
            if pat.search(t):
                errors.append(f"privacy scan hit in {p.relative_to(ROOT).as_posix()}: {pat.pattern}")
    if errors:
        for e in errors:
            print("FAIL:", e)
        return 1
    print("game-cheat-engineering repo checks: OK")
    return 0

if __name__ == "__main__":
    sys.exit(main())
