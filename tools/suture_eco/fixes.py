"""Safe, bounded mechanical auto-fixers for SutureAI-CN repositories."""

from __future__ import annotations

import shutil
from pathlib import Path

from suture_eco.checks import (
    REQUIRED_GITIGNORE_TOKENS,
    detect_repo_kind,
    discover_umbrella_repos,
    extract_config_env_vars,
    extract_env_example_keys,
)

STANDARD_GITATTRIBUTES = """* text=auto eol=lf
*.bat text eol=crlf
*.cmd text eol=crlf
*.ps1 text eol=crlf

*.png binary
*.jpg binary
*.jpeg binary
*.webp binary
*.ico binary
*.pdf binary
*.woff binary
*.woff2 binary
"""

BASELINE_GITIGNORE_BLOCK = """
# SutureAI-CN baseline hygiene guards
.env
.env.*
!.env.example
*.pem
*.key
*.p12
*.pfx
*.db
*.db-*
*.sqlite*
*.mp4
*.mov
*.webm
*.mkv
*.avi
.tmp/
"""

SKIP_DIRS = frozenset({".git", ".venv", "venv", "node_modules", "dist", "build"})


def _clean_tmp_dir(tmp_dir: Path, label: str, *, dry_run: bool) -> list[str]:
    actions: list[str] = []
    if not tmp_dir.is_dir():
        return actions
    for entry in sorted(tmp_dir.iterdir(), key=lambda p: p.name):
        if entry.name in {".gitkeep", "worktrees"}:
            continue
        actions.append(f"[{label}] remove ephemeral scratch {entry.relative_to(tmp_dir.parent)}")
        if not dry_run:
            if entry.is_dir() and not entry.is_symlink():
                shutil.rmtree(entry)
            else:
                entry.unlink(missing_ok=True)
    return actions


def _clean_python_caches(repo: Path, label: str, *, dry_run: bool) -> list[str]:
    actions: list[str] = []
    for path in sorted(repo.rglob("__pycache__")):
        if any(part in SKIP_DIRS for part in path.relative_to(repo).parts):
            continue
        if path.is_dir():
            actions.append(f"[{label}] remove cache dir {path.relative_to(repo)}")
            if not dry_run:
                shutil.rmtree(path, ignore_errors=True)
    return actions


def _ensure_gitattributes(repo: Path, label: str, *, dry_run: bool) -> list[str]:
    target = repo / ".gitattributes"
    if target.is_file():
        existing = target.read_text(encoding="utf-8", errors="ignore")
        if "eol=lf" in existing:
            return []
        actions = [f"[{label}] append LF normalization rule to .gitattributes"]
        if not dry_run:
            sep = "" if existing.endswith("\n") else "\n"
            target.write_text(existing + sep + "* text=auto eol=lf\n", encoding="utf-8")
        return actions
    actions = [f"[{label}] create standard .gitattributes"]
    if not dry_run:
        target.write_text(STANDARD_GITATTRIBUTES, encoding="utf-8")
    return actions


def _ensure_gitignore_guards(repo: Path, label: str, *, dry_run: bool) -> list[str]:
    target = repo / ".gitignore"
    if not target.is_file():
        actions = [f"[{label}] create baseline .gitignore"]
        if not dry_run:
            target.write_text(BASELINE_GITIGNORE_BLOCK.lstrip(), encoding="utf-8")
        return actions

    existing = target.read_text(encoding="utf-8", errors="ignore")
    lines = {
        line.strip()
        for line in existing.splitlines()
        if line.strip() and not line.strip().startswith("#")
    }
    missing = [tok for tok in REQUIRED_GITIGNORE_TOKENS if tok not in lines]
    if not missing:
        return []
    actions = [f"[{label}] append missing .gitignore patterns: {', '.join(missing)}"]
    if not dry_run:
        sep = "" if existing.endswith("\n") else "\n"
        addition = "\n# SutureAI-CN baseline hygiene guards\n" + "\n".join(missing) + "\n"
        target.write_text(existing + sep + addition, encoding="utf-8")
    return actions


def _sync_env_example_stubs(repo: Path, label: str, *, dry_run: bool) -> list[str]:
    repo_kind = detect_repo_kind(repo)
    if repo_kind not in {"platform", "scoring", "website"}:
        return []
    config_vars = extract_config_env_vars(repo, repo_kind)
    if not config_vars:
        return []

    targets = [repo / ".env.example"]
    if repo_kind == "platform" and (repo / "server" / ".env.example").is_file():
        targets.append(repo / "server" / ".env.example")

    actions: list[str] = []
    for env_file in targets:
        documented = extract_env_example_keys(env_file)
        missing = sorted(config_vars - documented)
        if not missing:
            continue
        rel = env_file.relative_to(repo)
        actions.append(f"[{label}] append env stubs to {rel}: {', '.join(missing)}")
        if not dry_run:
            existing = env_file.read_text(encoding="utf-8") if env_file.is_file() else ""
            sep = "" if (not existing or existing.endswith("\n")) else "\n"
            block = (
                "\n# Added by eco_doctor --sync-env-stubs\n"
                + "".join(f"# {name}=\n" for name in missing)
            )
            env_file.write_text(existing + sep + block, encoding="utf-8")
    return actions


def apply_repo_fixes(
    repo: Path,
    *,
    dry_run: bool = False,
    sync_env_stubs: bool = False,
) -> list[str]:
    repo = repo.resolve()
    label = repo.name
    actions: list[str] = []
    actions.extend(_clean_tmp_dir(repo / ".tmp", label, dry_run=dry_run))
    actions.extend(_clean_python_caches(repo, label, dry_run=dry_run))
    actions.extend(_ensure_gitattributes(repo, label, dry_run=dry_run))
    actions.extend(_ensure_gitignore_guards(repo, label, dry_run=dry_run))
    if sync_env_stubs:
        actions.extend(_sync_env_example_stubs(repo, label, dry_run=dry_run))
    return actions


def apply_umbrella_fixes(
    umbrella_root: Path,
    *,
    dry_run: bool = False,
    sync_env_stubs: bool = False,
) -> list[str]:
    umbrella_root = umbrella_root.resolve()
    actions: list[str] = []
    actions.extend(_clean_tmp_dir(umbrella_root / ".tmp", "umbrella", dry_run=dry_run))
    for repo in discover_umbrella_repos(umbrella_root):
        actions.extend(
            apply_repo_fixes(repo, dry_run=dry_run, sync_env_stubs=sync_env_stubs)
        )
    return actions
