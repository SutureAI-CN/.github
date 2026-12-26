"""Fast (<1s) umbrella snapshot for zero-repetition AI agent onboarding."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from suture_eco.checks import _git_output, detect_repo_kind, discover_umbrella_repos


def _extract_registered_keys(text: str, pattern: str) -> list[str]:
    return sorted(set(re.findall(pattern, text)))


def extract_repo_registries(repo: Path, repo_kind: str) -> dict[str, list[str]]:
    """Statically parse registered extension keys from source files without importing app deps."""
    registries: dict[str, list[str]] = {}

    if repo_kind == "platform":
        prov_init = repo / "server" / "app" / "providers" / "__init__.py"
        if prov_init.is_file():
            txt = prov_init.read_text(encoding="utf-8", errors="ignore")
            registries["scoringProviders"] = _extract_registered_keys(
                txt, r"""default_scoring_registry\.register\(\s*["']([^"']+)["']"""
            )
            registries["reportProviders"] = _extract_registered_keys(
                txt, r"""default_report_registry\.register\(\s*["']([^"']+)["']"""
            )
        router_reg = repo / "server" / "app" / "routers" / "registry.py"
        if router_reg.is_file():
            txt = router_reg.read_text(encoding="utf-8", errors="ignore")
            registries["routers"] = _extract_registered_keys(
                txt, r"""registry\.register\(\s*["']([^"']+)["']"""
            )
        demo_reg = repo / "server" / "demo" / "registry.json"
        if demo_reg.is_file():
            try:
                data = json.loads(demo_reg.read_text(encoding="utf-8"))
                registries["demoRecordings"] = sorted(
                    str(r.get("id")) for r in data.get("recordings", []) if r.get("id")
                )
            except json.JSONDecodeError:
                registries["demoRecordings"] = []

    elif repo_kind == "scoring":
        eng_reg = repo / "src" / "suture_scoring" / "engines" / "registry.py"
        if eng_reg.is_file():
            txt = eng_reg.read_text(encoding="utf-8", errors="ignore")
            registries["scoringEngines"] = _extract_registered_keys(
                txt, r"""registry\.register\(\s*["']([^"']+)["']"""
            )
        prompt_reg = repo / "src" / "suture_scoring" / "prompts.py"
        if prompt_reg.is_file():
            txt = prompt_reg.read_text(encoding="utf-8", errors="ignore")
            registries["promptTemplates"] = _extract_registered_keys(
                txt, r"""registry\.register\(\s*["']([^"']+)["']"""
            )

    elif repo_kind == "website":
        mod_reg = repo / "backend" / "app" / "registry.py"
        if mod_reg.is_file():
            txt = mod_reg.read_text(encoding="utf-8", errors="ignore")
            registries["backendModules"] = _extract_registered_keys(
                txt, r"""ModuleSpec\(\s*key\s*=\s*["']([^"']+)["']"""
            )
        widget_dir = repo / "backend" / "app" / "modules" / "widgets"
        if widget_dir.is_dir():
            widget_ids: set[str] = set()
            for py_f in widget_dir.glob("*.py"):
                txt = py_f.read_text(encoding="utf-8", errors="ignore")
                widget_ids.update(
                    re.findall(
                        r"""WidgetDescriptor\([^)]*?\bid\s*=\s*["']([^"']+)["']""",
                        txt,
                        re.DOTALL,
                    )
                )
            registries["backendWidgets"] = sorted(widget_ids)
        fe_widget = repo / "frontend" / "src" / "widgets" / "registry.js"
        if fe_widget.is_file():
            txt = fe_widget.read_text(encoding="utf-8", errors="ignore")
            m = re.search(r"WIDGET_REGISTRY\s*=\s*\{(.*?)\}", txt, re.DOTALL)
            if m:
                registries["frontendWidgets"] = sorted(
                    set(re.findall(r"""["']([a-z0-9_-]+)["']\s*:""", m.group(1)))
                )
        fe_section = repo / "frontend" / "src" / "sections" / "registry.js"
        if fe_section.is_file():
            txt = fe_section.read_text(encoding="utf-8", errors="ignore")
            m = re.search(r"DEFAULT_SECTION_ORDER\s*=\s*\[(.*?)\]", txt, re.DOTALL)
            if m:
                registries["frontendSections"] = re.findall(r"""["']([a-z0-9_-]+)["']""", m.group(1))

    elif repo_kind == "wiki":
        wiki_dir = repo / "wiki"
        if wiki_dir.is_dir():
            registries["wikiPages"] = sorted(
                p.relative_to(wiki_dir).as_posix()
                for p in wiki_dir.rglob("*.md")
                if p.name != "INDEX.md"
            )
        papers_dir = repo / "papers"
        if papers_dir.is_dir():
            registries["paperCards"] = sorted(
                p.relative_to(papers_dir).as_posix()
                for p in papers_dir.rglob("*.md")
                if p.name != "INDEX.md"
            )

    return registries


def _repo_git_summary(repo: Path) -> dict[str, Any]:
    branch = (_git_output(repo, ["rev-parse", "--abbrev-ref", "HEAD"]) or "unknown").strip()
    sha = (_git_output(repo, ["rev-parse", "--short", "HEAD"]) or "unknown").strip()
    porcelain = _git_output(repo, ["status", "--porcelain"]) or ""
    dirty_count = len([ln for ln in porcelain.splitlines() if ln.strip()])

    ahead_behind = None
    ab_raw = _git_output(repo, ["rev-list", "--left-right", "--count", "origin/main...HEAD"])
    if ab_raw and len(ab_raw.strip().split()) == 2:
        behind_s, ahead_s = ab_raw.strip().split()
        ahead_behind = {"behindMain": int(behind_s), "aheadMain": int(ahead_s)}

    wt_raw = _git_output(repo, ["worktree", "list", "--porcelain"]) or ""
    worktree_count = sum(1 for ln in wt_raw.splitlines() if ln.startswith("worktree "))

    return {
        "name": repo.name,
        "kind": detect_repo_kind(repo),
        "branch": branch,
        "head": sha,
        "dirtyFiles": dirty_count,
        "aheadBehindOriginMain": ahead_behind,
        "worktreeCount": worktree_count,
        "registries": extract_repo_registries(repo, detect_repo_kind(repo)),
    }


def collect_umbrella_snapshot(umbrella_root: Path) -> dict[str, Any]:
    umbrella_root = umbrella_root.resolve()
    repos = [_repo_git_summary(repo) for repo in discover_umbrella_repos(umbrella_root)]
    return {
        "umbrellaRoot": str(umbrella_root),
        "topology": {
            "cloudNode": [
                {"service": "platform", "port": "8000", "health": "/api/health"},
                {"service": "website", "port": "8080 -> 8010", "health": "/api/v1/health"},
            ],
            "computeNode": [
                {"service": "scoring", "port": "127.0.0.1:9000", "health": "/v1/health"},
            ],
        },
        "repos": repos,
        "commands": {
            "snapshot": "python3 code/.github/tools/eco_doctor.py snapshot --umbrella . --markdown",
            "testAll": "python3 code/.github/tools/eco_doctor.py run all --umbrella .",
            "syncMain": "python3 code/.github/tools/eco_doctor.py sync --umbrella .",
            "debug": "python3 code/.github/tools/eco_doctor.py debug --umbrella . --markdown",
            "deployCheckCloud": "python3 code/.github/tools/eco_doctor.py deploy-check --umbrella . --role cloud --env-mode prod --markdown",
            "deployCheckCompute": "python3 code/.github/tools/eco_doctor.py deploy-check --umbrella . --role compute --env-mode prod --markdown",
            "docDrift": "python3 code/.github/tools/eco_doctor.py doc-drift --umbrella . --markdown",
        },
    }


def format_snapshot_markdown(snap: dict[str, Any]) -> str:
    lines: list[str] = [
        "## 全仓速查快照（中文）",
        "",
        "### 1. 仓库与分支实时状态",
        "| 仓库 | 当前分支 | HEAD | 未提交数 | 相对 `origin/main` | Worktrees |",
        "| :--- | :--- | :--- | :---: | :--- | :---: |",
    ]
    for r in snap["repos"]:
        ab = r["aheadBehindOriginMain"]
        ab_txt = f"+{ab['aheadMain']} / -{ab['behindMain']}" if ab else "n/a"
        lines.append(
            f"| `{r['name']}` | `{r['branch']}` | `{r['head']}` | {r['dirtyFiles']} | {ab_txt} | {r['worktreeCount']} |"
        )

    lines.extend([
        "",
        "### 2. 部署拓扑与端口约定",
        "- **轻量云服务器（Cloud）**：`platform` (`:8000`, `/api/health`) + `website` (`:8080 -> :8010`, `/api/v1/health`)",
        "- **算力 / 内网机器（Compute）**：`scoring` (`127.0.0.1:9000`, `/v1/health`，经认证隧道或内网访问)",
        "",
        "### 3. 已注册扩展点清单",
    ])
    for r in snap["repos"]:
        if not r["registries"]:
            continue
        lines.append(f"- **`{r['name']}`**：")
        for reg_name, keys in r["registries"].items():
            key_list = ", ".join(f"`{k}`" for k in keys) if keys else "(空)"
            lines.append(f"  - `{reg_name}`: {key_list}")

    lines.extend([
        "",
        "### 4. 标准一键命令（避免重复摸索）",
        "```bash",
        f"# 跑全仓离线测试 / 构建 / Compose 校验\n{snap['commands']['testAll']}",
        f"# 合入 PR 后安全同步回 main 并清理旧分支\n{snap['commands']['syncMain']}",
        f"# 全栈联调排障（健康探测 + SQLite 失败任务只读诊断）\n{snap['commands']['debug']}",
        f"# 双机上线前体检（云端 / 算力端）\n{snap['commands']['deployCheckCloud']}\n{snap['commands']['deployCheckCompute']}",
        f"# 文档欠账扫描\n{snap['commands']['docDrift']}",
        "```",
    ])
    return "\n".join(lines)


def format_snapshot_text(snap: dict[str, Any]) -> str:
    lines = [f"SutureAI-CN Snapshot ({snap['umbrellaRoot']})"]
    for r in snap["repos"]:
        ab = r["aheadBehindOriginMain"]
        ab_txt = f"+{ab['aheadMain']}/-{ab['behindMain']}" if ab else "n/a"
        lines.append(
            f"  {r['name']:10s} branch={r['branch']} head={r['head']} dirty={r['dirtyFiles']} origin/main={ab_txt}"
        )
        for reg_name, keys in r["registries"].items():
            lines.append(f"    - {reg_name}: {', '.join(keys) or '(none)'}")
    return "\n".join(lines)
