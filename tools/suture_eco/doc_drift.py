"""Documentation drift radar: detects newly added registries/configs missing from docs."""

from __future__ import annotations

from pathlib import Path

from suture_eco import Finding, Report
from suture_eco.checks import check_env_sync, detect_repo_kind, discover_umbrella_repos
from suture_eco.snapshot import extract_repo_registries


def _collect_repo_doc_corpus(repo: Path) -> str:
    chunks: list[str] = []
    for rel in ("AGENTS.md", "README.md", "QUICKSTART.md"):
        p = repo / rel
        if p.is_file():
            chunks.append(p.read_text(encoding="utf-8", errors="ignore"))
    docs_dir = repo / "docs"
    if docs_dir.is_dir():
        for md in sorted(docs_dir.rglob("*.md")):
            chunks.append(md.read_text(encoding="utf-8", errors="ignore"))
    return "\n".join(chunks)


def check_repo_doc_drift(repo: Path) -> list[Finding]:
    repo = repo.resolve()
    kind = detect_repo_kind(repo)
    name = repo.name
    findings: list[Finding] = []

    if kind not in {"platform", "scoring", "website"}:
        return findings

    playbook = repo / "docs" / "extension-playbook.md"
    if not playbook.is_file():
        findings.append(
            Finding(
                check="doc-drift",
                severity="warning",
                repo=name,
                path="docs/extension-playbook.md",
                message="Missing L2 `docs/extension-playbook.md` (open a standalone `docs/*` PR to add it).",
            )
        )

    corpus = _collect_repo_doc_corpus(repo)
    registries = extract_repo_registries(repo, kind)
    for reg_name, keys in registries.items():
        # Demo recording IDs are runtime fixtures, not structural architecture keys
        if reg_name == "demoRecordings":
            continue
        missing = [k for k in keys if k not in corpus]
        if missing:
            findings.append(
                Finding(
                    check="doc-drift",
                    severity="warning",
                    repo=name,
                    path="docs/extension-playbook.md",
                    message=(
                        f"Registered `{reg_name}` key(s) undocumented in repo docs: "
                        f"{', '.join(missing)} (queue for standalone `docs/*` PR)."
                    ),
                )
            )

    for env_finding in check_env_sync(repo, name, kind):
        findings.append(
            Finding(
                check="doc-drift",
                severity=env_finding.severity,
                repo=name,
                path=env_finding.path,
                message=env_finding.message,
                fixable=env_finding.fixable,
            )
        )

    return findings


def check_umbrella_doc_drift(umbrella_root: Path) -> Report:
    root = umbrella_root.resolve()
    report = Report()
    service_repos: list[str] = []
    for repo in discover_umbrella_repos(root):
        kind = detect_repo_kind(repo)
        if kind in {"platform", "scoring", "website"}:
            service_repos.append(repo.name)
            report.checked_repos.append(repo.name)
            report.findings.extend(check_repo_doc_drift(repo))

    wiki_repo = root / "code" / "wiki"
    wiki_dir = wiki_repo / "wiki"
    if wiki_dir.is_dir():
        report.checked_repos.append("wiki")
        content_pages = [p for p in wiki_dir.rglob("*.md") if p.name != "INDEX.md"]
        if not content_pages:
            report.findings.append(
                Finding(
                    check="doc-drift",
                    severity="warning",
                    repo="wiki",
                    path="wiki/INDEX.md",
                    message=(
                        "code/wiki is in meta-skeleton state; populate human-reviewed pages "
                        "manually after major milestones (read-only reminder, never auto-generate)."
                    ),
                    fixable=False,
                )
            )
        else:
            wiki_corpus = "\n".join(
                p.read_text(encoding="utf-8", errors="ignore") for p in content_pages
            )
            unreferenced = [svc for svc in service_repos if svc not in wiki_corpus]
            if unreferenced:
                report.findings.append(
                    Finding(
                        check="doc-drift",
                        severity="warning",
                        repo="wiki",
                        path="wiki/INDEX.md",
                        message=(
                            "Read-only milestone reminder: service repo(s) not yet referenced in "
                            f"code/wiki/wiki/: {', '.join(unreferenced)} (human review required; do not auto-generate)."
                        ),
                        fixable=False,
                    )
                )

    return report
