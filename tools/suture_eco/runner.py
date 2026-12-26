"""Unified cross-platform task runner and safe post-merge repository sync."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path
from typing import Literal

from suture_eco.checks import _git_output, detect_repo_kind

TaskKind = Literal["test", "build", "compose", "all"]


def _is_wsl_linux() -> bool:
    if sys.platform != "linux":
        return False
    try:
        return "microsoft" in Path("/proc/version").read_text(encoding="utf-8", errors="ignore").lower()
    except OSError:
        return False


def _to_windows_path(posix_path: Path) -> str:
    s = str(posix_path.resolve())
    if s.startswith("/mnt/") and len(s) >= 7 and s[6] == "/":
        drive = s[5].upper()
        rest = s[7:].replace("/", "\\")
        return f"{drive}:\\{rest}"
    return s


def _run_cmd(cmd: list[str], cwd: Path) -> tuple[int, str]:
    res = subprocess.run(
        cmd,
        cwd=str(cwd),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=False,
    )
    out = (res.stdout or "") + (("\n" + res.stderr) if res.stderr else "")
    return res.returncode, out.strip()


def _has_open_pr(repo: Path, branch: str) -> bool | None:
    if shutil.which("gh") is None:
        return None
    rc, out = _run_cmd(
        ["gh", "pr", "list", "--head", branch, "--state", "open", "--json", "number"],
        cwd=repo,
    )
    if rc != 0:
        return None
    return out.strip() not in {"", "[]"}


def sync_repos(repos: list[Path], *, dry_run: bool = False) -> list[str]:
    """Safely fast-forward clean merged repos to origin/main and prune merged local branches."""
    logs: list[str] = []
    for repo in repos:
        repo = repo.resolve()
        name = repo.name
        porcelain = _git_output(repo, ["status", "--porcelain"]) or ""
        if porcelain.strip():
            logs.append(f"[SKIP] {name}: working tree has uncommitted changes; untouched.")
            continue

        if not dry_run:
            _run_cmd(["git", "fetch", "origin", "--prune"], cwd=repo)

        has_origin_main = (
            _git_output(repo, ["rev-parse", "--verify", "refs/remotes/origin/main"]) is not None
        )
        branch = (_git_output(repo, ["rev-parse", "--abbrev-ref", "HEAD"]) or "").strip()

        if branch and branch != "main" and has_origin_main:
            open_pr = _has_open_pr(repo, branch)
            is_merged_commit = (
                _run_cmd(["git", "merge-base", "--is-ancestor", "HEAD", "origin/main"], cwd=repo)[0]
                == 0
            )
            remote_ref_exists = (
                _git_output(repo, ["rev-parse", "--verify", f"refs/remotes/origin/{branch}"])
                is not None
            )
            safe_to_switch = is_merged_commit or (open_pr is False) or (
                open_pr is None and not remote_ref_exists
            )
            if not safe_to_switch:
                logs.append(
                    f"[KEEP] {name}: branch '{branch}' still active/open PR; updated local `main` ref only."
                )
                if not dry_run:
                    _run_cmd(["git", "branch", "-f", "main", "origin/main"], cwd=repo)
                continue
            logs.append(f"[SYNC] {name}: switch '{branch}' -> 'main' and fast-forward.")
            if not dry_run:
                rc, out = _run_cmd(["git", "checkout", "main"], cwd=repo)
                if rc != 0:
                    logs.append(f"[WARN] {name}: checkout main failed: {out}")
                    continue

        if has_origin_main:
            current = (_git_output(repo, ["rev-parse", "--abbrev-ref", "HEAD"]) or "").strip()
            if current == "main" or dry_run:
                logs.append(f"[SYNC] {name}: pull --ff-only origin main.")
                if not dry_run and current == "main":
                    rc, out = _run_cmd(["git", "pull", "--ff-only", "origin", "main"], cwd=repo)
                    if rc != 0:
                        logs.append(f"[WARN] {name}: fast-forward failed: {out}")

        # Delete local branches whose remote tracking branch is gone or merged into origin/main
        refs_raw = _git_output(
            repo, ["for-each-ref", "--format=%(refname:short)|%(upstream:track)", "refs/heads"]
        ) or ""
        current_now = (_git_output(repo, ["rev-parse", "--abbrev-ref", "HEAD"]) or "").strip()
        for line in refs_raw.splitlines():
            if "|" not in line:
                continue
            b_name, track = line.split("|", 1)
            if b_name in {"main", current_now}:
                continue
            is_gone = "[gone]" in track
            is_ancestor = has_origin_main and (
                _run_cmd(
                    ["git", "merge-base", "--is-ancestor", f"refs/heads/{b_name}", "origin/main"],
                    cwd=repo,
                )[0]
                == 0
            )
            if is_gone or is_ancestor:
                logs.append(f"[PRUNE] {name}: delete merged/gone local branch '{b_name}'.")
                if not dry_run:
                    _run_cmd(["git", "branch", "-D", b_name], cwd=repo)

        if not dry_run:
            _run_cmd(["git", "worktree", "prune"], cwd=repo)

    return logs


def _pytest_command(venv_dir: Path, basetemp: Path) -> list[str]:
    win_py = venv_dir / "Scripts" / "python.exe"
    posix_py = venv_dir / "bin" / "python"
    if _is_wsl_linux() and win_py.is_file():
        return [str(win_py), "-m", "pytest", f"--basetemp={_to_windows_path(basetemp)}"]
    if posix_py.is_file():
        return [str(posix_py), "-m", "pytest", f"--basetemp={basetemp}"]
    if win_py.is_file():
        return [str(win_py), "-m", "pytest", f"--basetemp={basetemp}"]
    return [sys.executable, "-m", "pytest", f"--basetemp={basetemp}"]


def _npm_command(npm_subcmd: str, cwd: Path) -> list[str]:
    if _is_wsl_linux() and (cwd / "node_modules" / "@esbuild" / "win32-x64").is_dir():
        return ["cmd.exe", "/c", f"call npm {npm_subcmd}"]
    return ["npm", *npm_subcmd.split()]


def _docker_compose_config_command() -> list[str] | None:
    if shutil.which("docker"):
        return ["docker", "compose", "config", "-q"]
    if _is_wsl_linux() and shutil.which("cmd.exe"):
        return ["cmd.exe", "/c", "docker compose config -q"]
    return None


def run_repo_tasks(
    repos: list[Path],
    task: TaskKind,
    *,
    umbrella_root: Path,
) -> tuple[bool, list[str]]:
    """Run unified test, build, compose, or all checks across selected repos."""
    all_ok = True
    logs: list[str] = []
    tmp_root = umbrella_root.resolve() / ".tmp"
    created_basetemps: list[Path] = []

    try:
        for repo in repos:
            repo = repo.resolve()
            kind = detect_repo_kind(repo)
            name = repo.name

            if kind == ".github":
                if task in {"test", "all"}:
                    rc, out = _run_cmd([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"], repo)
                    status = "PASS" if rc == 0 else "FAIL"
                    logs.append(f"[{status}] {name}/test (unittest)")
                    if rc != 0:
                        all_ok = False
                        logs.append(out)
                continue

            if kind == "wiki":
                if task in {"test", "all"}:
                    if (repo / "tests").is_dir():
                        rc, out = _run_cmd(
                            [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
                            repo,
                        )
                        logs.append(f"[{'PASS' if rc == 0 else 'FAIL'}] {name}/test (unittest)")
                        if rc != 0:
                            all_ok = False
                            logs.append(out)
                    doctor = repo / "scripts" / "wiki_doctor.py"
                    if doctor.is_file():
                        rc2, out2 = _run_cmd(
                            [sys.executable, str(doctor), "check", "--repo", str(repo)],
                            repo,
                        )
                        logs.append(f"[{'PASS' if rc2 == 0 else 'FAIL'}] {name}/wiki_doctor check")
                        if rc2 != 0:
                            all_ok = False
                            logs.append(out2)
                continue

            if task in {"test", "all"}:
                if kind == "platform":
                    bt = tmp_root / "pytest-platform"
                    created_basetemps.append(bt)
                    rc, out = _run_cmd(_pytest_command(repo / "server" / ".venv", bt), repo / "server")
                    summary = out.splitlines()[-1] if out.splitlines() else ""
                    logs.append(f"[{'PASS' if rc == 0 else 'FAIL'}] {name}/backend pytest: {summary}")
                    if rc != 0:
                        all_ok = False
                        logs.append(out)
                elif kind == "scoring":
                    bt = tmp_root / "pytest-scoring"
                    created_basetemps.append(bt)
                    rc, out = _run_cmd(_pytest_command(repo / ".venv", bt), repo)
                    summary = out.splitlines()[-1] if out.splitlines() else ""
                    logs.append(f"[{'PASS' if rc == 0 else 'FAIL'}] {name}/pytest: {summary}")
                    if rc != 0:
                        all_ok = False
                        logs.append(out)
                elif kind == "website":
                    bt = tmp_root / "pytest-website"
                    created_basetemps.append(bt)
                    rc, out = _run_cmd(_pytest_command(repo / "backend" / ".venv", bt), repo / "backend")
                    summary = out.splitlines()[-1] if out.splitlines() else ""
                    logs.append(f"[{'PASS' if rc == 0 else 'FAIL'}] {name}/backend pytest: {summary}")
                    if rc != 0:
                        all_ok = False
                        logs.append(out)

                    rc2, out2 = _run_cmd(_npm_command("test", repo / "frontend"), repo / "frontend")
                    logs.append(f"[{'PASS' if rc2 == 0 else 'FAIL'}] {name}/frontend npm test")
                    if rc2 != 0:
                        all_ok = False
                        logs.append(out2)

            if task in {"build", "all"}:
                if kind == "platform":
                    rc, out = _run_cmd(_npm_command("run build", repo), repo)
                    logs.append(f"[{'PASS' if rc == 0 else 'FAIL'}] {name}/frontend build")
                    if rc != 0:
                        all_ok = False
                        logs.append(out)
                elif kind == "website":
                    rc, out = _run_cmd(_npm_command("run build", repo / "frontend"), repo / "frontend")
                    logs.append(f"[{'PASS' if rc == 0 else 'FAIL'}] {name}/frontend build")
                    if rc != 0:
                        all_ok = False
                        logs.append(out)

            if task in {"compose", "all"} and (repo / "docker-compose.yml").is_file():
                d_cmd = _docker_compose_config_command()
                if d_cmd is None:
                    logs.append(f"[SKIP] {name}/compose: docker CLI not found.")
                else:
                    rc, out = _run_cmd(d_cmd, repo)
                    logs.append(f"[{'PASS' if rc == 0 else 'FAIL'}] {name}/docker compose config -q")
                    if rc != 0:
                        all_ok = False
                        logs.append(out)
    finally:
        for bt in created_basetemps:
            if bt.exists():
                shutil.rmtree(bt, ignore_errors=True)

    return all_ok, logs
