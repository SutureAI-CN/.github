#!/usr/bin/env python3
"""SutureAI-CN Ecosystem Doctor & Safe Auto-Fix CLI (stdlib Python 3.11+).

Usage:
  python3 code/.github/tools/eco_doctor.py check --umbrella /path/to/ar-suture-ai --markdown
  python3 code/.github/tools/eco_doctor.py check --repo . --base-ref origin/main --ci-pr-body pr.md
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
    load_golden_contract,
    run_repo_checks,
    run_umbrella_checks,
)
from suture_eco.fixes import apply_repo_fixes, apply_umbrella_fixes  # noqa: E402


def format_markdown(report: Report) -> str:
    lines: list[str] = [
        "## 生态巡检报告（中文）",
        "",
        f"- **巡检仓库**：{', '.join(report.checked_repos) or '(无)'}",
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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="eco_doctor",
        description="SutureAI-CN repository hygiene, decoupling, registry, and contract inspector.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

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
    p_check.add_argument(
        "--strict-warnings",
        action="store_true",
        help="Return non-zero exit code if warnings are present.",
    )

    p_fix = sub.add_parser("fix", help="Apply safe mechanical fixes (caches, .gitattributes, .gitignore).")
    fix_target = p_fix.add_mutually_exclusive_group(required=True)
    fix_target.add_argument("--repo", type=Path, help="Single Git repository directory to fix.")
    fix_target.add_argument("--umbrella", type=Path, help="Umbrella workspace root containing `code/`.")
    p_fix.add_argument("--dry-run", action="store_true", help="Preview fixes without writing files.")
    p_fix.add_argument(
        "--sync-env-stubs",
        action="store_true",
        help="Append commented `# VAR=` stubs for missing config env vars in .env.example.",
    )
    p_fix.add_argument("--json", action="store_true", help="Output JSON summary.")
    p_fix.add_argument("--markdown", action="store_true", help="Output Chinese Markdown summary.")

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
                args.repo,
                dry_run=args.dry_run,
                sync_env_stubs=args.sync_env_stubs,
            )
            checked = [args.repo.resolve().name]
        else:
            actions = apply_umbrella_fixes(
                args.umbrella,
                dry_run=args.dry_run,
                sync_env_stubs=args.sync_env_stubs,
            )
            checked = ["umbrella"]
        report = Report(checked_repos=checked, applied_fixes=actions)
        if args.json:
            print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
        elif args.markdown:
            print(format_markdown(report))
        else:
            prefix = "[DRY-RUN] " if args.dry_run else ""
            if not actions:
                print(f"{prefix}No mechanical fixes needed.")
            else:
                for act in actions:
                    print(f"{prefix}{act}")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
