#!/usr/bin/env python3
"""SutureAI-CN Ecosystem Doctor, Ops Debugger, Deploy Checker & Task Runner CLI (stdlib Python 3.11+).

Usage:
  python3 code/.github/tools/eco_doctor.py snapshot --umbrella . --markdown
  python3 code/.github/tools/eco_doctor.py run all --umbrella .
  python3 code/.github/tools/eco_doctor.py sync --umbrella .
  python3 code/.github/tools/eco_doctor.py debug --umbrella . --markdown
  python3 code/.github/tools/eco_doctor.py deploy-check --umbrella . --role cloud --env-mode prod --markdown
  python3 code/.github/tools/eco_doctor.py smoke --platform-url http://127.0.0.1:8000 --scoring-url http://127.0.0.1:9000
  python3 code/.github/tools/eco_doctor.py doc-drift --umbrella . --markdown
  python3 code/.github/tools/eco_doctor.py check --umbrella . --markdown
  python3 code/.github/tools/eco_doctor.py fix --repo . --dry-run
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from suture_eco import Report  # noqa: E402
from suture_eco.checks import (  # noqa: E402
    discover_umbrella_repos,
    load_golden_contract,
    run_repo_checks,
    run_umbrella_checks,
)
from suture_eco.doc_drift import check_repo_doc_drift, check_umbrella_doc_drift  # noqa: E402
from suture_eco.fixes import apply_repo_fixes, apply_umbrella_fixes  # noqa: E402
from suture_eco.ops import (  # noqa: E402
    format_debug_markdown,
    run_debug_diagnostics,
    run_deploy_check,
    run_smoke_probes,
)
from suture_eco.runner import run_repo_tasks, sync_repos  # noqa: E402
from suture_eco.snapshot import (  # noqa: E402
    collect_umbrella_snapshot,
    format_snapshot_markdown,
    format_snapshot_text,
)


def format_markdown(report: Report, title: str = "## 生态巡检报告（中文）") -> str:
    lines: list[str] = [
        title,
        "",
        f"- **覆盖仓库**：{', '.join(report.checked_repos) or '(无)'}",
        f"- **阻断错误（Error）**：`{len(report.errors)}`",
        f"- **改进告警（Warning）**：`{len(report.warnings)}`",
    ]
    if report.applied_fixes:
        lines.append(f"- **已执行修复项**：`{len(report.applied_fixes)}`")
    lines.append("")

    if not report.findings:
        lines.append("全部检查项均已通过，未发现违规或漂移。")
    else:
        lines.append("| 级别 | 仓库 | 检查项 | 路径 | 说明 | 可自动修复 |")
        lines.append("| :--- | :--- | :--- | :--- | :--- | :--- |")
        for f in report.findings:
            sev = "ERROR" if f.severity == "error" else "WARN"
            loc = f"`{f.path}`" if f.path else "-"
            msg = f.message.replace("|", "\\|")
            fix = "是" if f.fixable else "否"
            lines.append(f"| {sev} | `{f.repo}` | `{f.check}` | {loc} | {msg} | {fix} |")

    if report.applied_fixes:
        lines.append("")
        lines.append("### 自动修复记录")
        for action in report.applied_fixes:
            lines.append(f"- {action}")

    return "\n".join(lines)


def format_text(report: Report) -> str:
    lines = [
        f"SutureAI-CN eco_doctor: repos=[{', '.join(report.checked_repos)}] "
        f"errors={len(report.errors)} warnings={len(report.warnings)}"
    ]
    for f in report.findings:
        loc = f" ({f.path})" if f.path else ""
        fix_tag = " [fixable]" if f.fixable else ""
        lines.append(f"  [{f.severity.upper()}] {f.repo}/{f.check}{loc}: {f.message}{fix_tag}")
    for action in report.applied_fixes:
        lines.append(f"  [FIX] {action}")
    return "\n".join(lines)


def _resolve_target_repos(repo: Path | None, umbrella: Path | None) -> tuple[list[Path], Path]:
    if repo is not None:
        resolved = repo.resolve()
        parent_umbrella = resolved.parent.parent if resolved.parent.name == "code" else resolved
        return [resolved], parent_umbrella
    assert umbrella is not None
    root = umbrella.resolve()
    return discover_umbrella_repos(root), root


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="eco_doctor",
        description="SutureAI-CN repository hygiene, ops debugging, deploy check, and unified runner.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # 1. check
    p_check = sub.add_parser("check", help="Run read-only ecosystem inspection checks.")
    target = p_check.add_mutually_exclusive_group(required=True)
    target.add_argument("--repo", type=Path, help="Single Git repository directory to check.")
    target.add_argument("--umbrella", type=Path, help="Umbrella workspace root containing `code/`.")
    p_check.add_argument("--base-ref", default=None, help="Git base ref for docs-vs-code diff check.")
    p_check.add_argument("--branch-name", default=None, help="Explicit branch name for docs-vs-code check.")
    p_check.add_argument("--ci-pr-body", type=Path, default=None, help="File containing PR body markdown.")
    p_check.add_argument("--contract", type=Path, default=None, help="Override golden contract JSON path.")
    p_check.add_argument("--json", action="store_true", help="Output machine-readable JSON.")
    p_check.add_argument("--markdown", action="store_true", help="Output Chinese Markdown report.")
    p_check.add_argument("--strict-warnings", action="store_true", help="Exit non-zero on warnings.")

    # 2. fix
    p_fix = sub.add_parser("fix", help="Apply safe mechanical fixes (caches, .gitattributes, .gitignore).")
    fix_target = p_fix.add_mutually_exclusive_group(required=True)
    fix_target.add_argument("--repo", type=Path)
    fix_target.add_argument("--umbrella", type=Path)
    p_fix.add_argument("--dry-run", action="store_true")
    p_fix.add_argument("--sync-env-stubs", action="store_true")
    p_fix.add_argument("--json", action="store_true")
    p_fix.add_argument("--markdown", action="store_true")

    # 3. snapshot
    p_snap = sub.add_parser("snapshot", help="Fast (<1s) umbrella status, topology, and registry snapshot.")
    p_snap.add_argument("--umbrella", type=Path, required=True)
    p_snap.add_argument("--json", action="store_true")
    p_snap.add_argument("--markdown", action="store_true")

    # 4. sync
    p_sync = sub.add_parser("sync", help="Safely fast-forward merged repos to origin/main and prune old branches.")
    sync_target = p_sync.add_mutually_exclusive_group(required=True)
    sync_target.add_argument("--repo", type=Path)
    sync_target.add_argument("--umbrella", type=Path)
    p_sync.add_argument("--dry-run", action="store_true")

    # 5. run
    p_run = sub.add_parser("run", help="Unified cross-platform test/build/compose task runner.")
    p_run.add_argument("task", choices=["test", "build", "compose", "all"])
    run_target = p_run.add_mutually_exclusive_group(required=True)
    run_target.add_argument("--repo", type=Path)
    run_target.add_argument("--umbrella", type=Path)

    # 6. debug
    p_dbg = sub.add_parser("debug", help="Full-stack config, HTTP health, and read-only SQLite failure diagnostics.")
    p_dbg.add_argument("--umbrella", type=Path, required=True)
    p_dbg.add_argument("--no-http", action="store_true", help="Skip live HTTP health probes.")
    p_dbg.add_argument("--timeout", type=float, default=2.0)
    p_dbg.add_argument("--json", action="store_true")
    p_dbg.add_argument("--markdown", action="store_true")

    # 7. deploy-check
    p_dep = sub.add_parser("deploy-check", help="Pre-deployment config & security validation for split-node topology.")
    dep_target = p_dep.add_mutually_exclusive_group(required=True)
    dep_target.add_argument("--repo", type=Path)
    dep_target.add_argument("--umbrella", type=Path)
    p_dep.add_argument("--role", choices=["all", "cloud", "compute"], default="all")
    p_dep.add_argument("--env-mode", choices=["dev", "prod"], default="prod")
    p_dep.add_argument("--json", action="store_true")
    p_dep.add_argument("--markdown", action="store_true")
    p_dep.add_argument("--strict-warnings", action="store_true")

    # 8. smoke
    p_smk = sub.add_parser("smoke", help="Run live HTTP health and v1 capability smoke checks.")
    p_smk.add_argument("--platform-url", default=None)
    p_smk.add_argument("--website-url", default=None)
    p_smk.add_argument("--scoring-url", default=None)
    p_smk.add_argument("--scoring-api-key", default=None)
    p_smk.add_argument("--timeout", type=float, default=5.0)
    p_smk.add_argument("--json", action="store_true")

    # 9. doc-drift
    p_doc = sub.add_parser("doc-drift", help="Detect registered capabilities or env vars missing from repo docs.")
    doc_target = p_doc.add_mutually_exclusive_group(required=True)
    doc_target.add_argument("--repo", type=Path)
    doc_target.add_argument("--umbrella", type=Path)
    p_doc.add_argument("--json", action="store_true")
    p_doc.add_argument("--markdown", action="store_true")
    p_doc.add_argument("--strict-warnings", action="store_true")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "check":
        golden = load_golden_contract(args.contract)
        if args.repo is not None:
            report = run_repo_checks(
                args.repo,
                base_ref=args.base_ref,
                branch_name=args.branch_name,
                pr_body_path=args.ci_pr_body,
                golden_contract=golden,
            )
        else:
            report = run_umbrella_checks(args.umbrella, golden_contract=golden)

        if args.json:
            print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
        elif args.markdown:
            print(format_markdown(report))
        else:
            print(format_text(report))

        if report.errors:
            return 1
        if args.strict_warnings and report.warnings:
            return 2
        return 0

    if args.command == "fix":
        if args.repo is not None:
            actions = apply_repo_fixes(
                args.repo, dry_run=args.dry_run, sync_env_stubs=args.sync_env_stubs
            )
            checked = [args.repo.resolve().name]
        else:
            actions = apply_umbrella_fixes(
                args.umbrella, dry_run=args.dry_run, sync_env_stubs=args.sync_env_stubs
            )
            checked = ["umbrella"]
        report = Report(checked_repos=checked, applied_fixes=actions)
        if args.json:
            print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
        elif args.markdown:
            print(format_markdown(report))
        else:
            prefix = "[DRY-RUN] " if args.dry_run else ""
            print("\n".join(f"{prefix}{a}" for a in actions) if actions else f"{prefix}No mechanical fixes needed.")
        return 0

    if args.command == "snapshot":
        snap = collect_umbrella_snapshot(args.umbrella)
        if args.json:
            print(json.dumps(snap, ensure_ascii=False, indent=2))
        elif args.markdown:
            print(format_snapshot_markdown(snap))
        else:
            print(format_snapshot_text(snap))
        return 0

    if args.command == "sync":
        repos, _ = _resolve_target_repos(args.repo, args.umbrella)
        logs = sync_repos(repos, dry_run=args.dry_run)
        prefix = "[DRY-RUN] " if args.dry_run else ""
        print("\n".join(f"{prefix}{ln}" for ln in logs) if logs else f"{prefix}All repositories already up to date.")
        return 0

    if args.command == "run":
        repos, umbrella_root = _resolve_target_repos(args.repo, args.umbrella)
        ok, logs = run_repo_tasks(repos, args.task, umbrella_root=umbrella_root)
        print("\n".join(logs))
        return 0 if ok else 1

    if args.command == "debug":
        diag = run_debug_diagnostics(
            args.umbrella,
            probe_http=not args.no_http,
            timeout_s=args.timeout,
        )
        if args.json:
            print(json.dumps(diag, ensure_ascii=False, indent=2))
        else:
            print(format_debug_markdown(diag))
        return 0

    if args.command == "deploy-check":
        target_path = args.repo if args.repo is not None else args.umbrella
        report = run_deploy_check(target_path, role=args.role, env_mode=args.env_mode)
        if args.json:
            print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
        elif args.markdown:
            print(format_markdown(report, title="## 上线前体检报告（中文）"))
        else:
            print(format_text(report))
        if report.errors:
            return 1
        if args.strict_warnings and report.warnings:
            return 2
        return 0

    if args.command == "smoke":
        if not any((args.platform_url, args.website_url, args.scoring_url)):
            parser.error("Provide at least one of --platform-url, --website-url, or --scoring-url.")
        results = run_smoke_probes(
            platform_url=args.platform_url,
            website_url=args.website_url,
            scoring_url=args.scoring_url,
            scoring_api_key=args.scoring_api_key,
            timeout_s=args.timeout,
        )
        if args.json:
            print(json.dumps(results, ensure_ascii=False, indent=2))
        else:
            for svc, info in results.items():
                print(f"[{'PASS' if info.get('ok') else 'FAIL'}] {svc}: {json.dumps(info, ensure_ascii=False)}")
        return 0 if all(info.get("ok") for info in results.values()) else 1

    if args.command == "doc-drift":
        if args.repo is not None:
            findings = check_repo_doc_drift(args.repo)
            report = Report(checked_repos=[args.repo.resolve().name], findings=findings)
        else:
            report = check_umbrella_doc_drift(args.umbrella)
        if args.json:
            print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
        elif args.markdown:
            print(format_markdown(report, title="## 文档欠账扫描报告（中文）"))
        else:
            print(format_text(report))
        if report.errors:
            return 1
        if args.strict_warnings and report.warnings:
            return 2
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
