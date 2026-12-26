"""Core ecosystem detectors for SutureAI-CN repositories."""

from __future__ import annotations

import fnmatch
import json
import re
import subprocess
from pathlib import Path, PurePosixPath
from typing import Any

from suture_eco import Finding, Report

KEY_PATTERNS = ("*.pem", "*.key", "*.p12", "*.pfx")
DB_PATTERNS = (
    "*.db",
    "*.db-*",
    "*.db?*",
    "*.sqlite",
    "*.sqlite3",
    "*.sqlite-*",
    "*.sqlite3-*",
)
VIDEO_PATTERNS = ("*.mp4", "*.mov", "*.webm", "*.mkv", "*.avi")
LATEX_AUX_PATTERNS = ("*.aux", "*.fdb_latexmk", "*.fls", "*.xdv", "*.synctex.gz")
FORBIDDEN_FILENAMES = frozenset(
    {"test1.py", "temp.md", "tmp.json", "final_v2.py"}
)
REQUIRED_GITIGNORE_TOKENS = (
    ".env",
    "!.env.example",
    "*.pem",
    "*.key",
    "*.db",
    "*.mp4",
    ".tmp/",
)

NEUTRAL_BRIDGE_PATHS = frozenset({".env.example", "server/.env.example"})
DOC_EXACT_NAMES = frozenset(
    {"AGENTS.md", "README.md", "QUICKSTART.md", "PULL_REQUEST_TEMPLATE.md", "CONTRIBUTING.md"}
)
DOC_EXTENSIONS = frozenset({".tex", ".pdf", ".bib"})

HOST_PATH_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"[A-Za-z]:\\Users\\"), "hardcoded Windows user path"),
    (re.compile(r"[A-Za-z]:\\ws-dev\\"), "hardcoded local workspace path"),
    (re.compile(r"/mnt/[a-z]/ws-dev/"), "hardcoded WSL mount workspace path"),
    (re.compile(r"/home/[A-Za-z0-9_.-]+/"), "hardcoded Linux home directory path"),
)

SECRET_TOKEN_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b(?:ghp|gho)_[A-Za-z0-9]{20,}\b"), "possible GitHub token"),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"), "possible API secret key"),
    (re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"), "possible Google API key"),
)

CJK_RE = re.compile(r"[\u4e00-\u9fff]")
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
RAW_GIT_LOG_RE = re.compile(r"^[0-9a-f]{7,40}\s+\w+", re.MULTILINE)
UNFILLED_CLOSES_RE = re.compile(r"^\s*-\s*Closes\s*#\s*$", re.MULTILINE | re.IGNORECASE)

SCORING_IMPORT_RE = re.compile(r"^\s*(?:from|import)\s+suture_scoring\b", re.MULTILINE)
FRONTEND_BACKEND_IMPORT_RE = re.compile(
    r"""(?:from\s+["'][^"']*(?:\.\./)+(?:server|backend)/|import\s*\(\s*["'][^"']*(?:\.\./)+(?:server|backend)/)"""
)
PORT_9000_LINE_RE = re.compile(r"""^\s*-\s*["']?([^"'\s#]+:9000|9000:9000)["']?""", re.MULTILINE)


def _git_output(repo: Path, args: list[str]) -> str | None:
    try:
        res = subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True,
            text=False,
            check=False,
        )
    except OSError:
        return None
    if res.returncode != 0:
        return None
    return res.stdout.decode("utf-8", errors="surrogateescape")


def git_tracked_files(repo: Path) -> list[str]:
    raw = _git_output(repo, ["ls-files", "-z"])
    if raw is None:
        return []
    return [entry for entry in raw.split("\0") if entry]


def is_git_repo(path: Path) -> bool:
    return (path / ".git").exists()


def detect_repo_kind(repo: Path) -> str:
    name = repo.name.lower()
    if name == ".github" or (repo / "PULL_REQUEST_TEMPLATE.md").is_file():
        return ".github"
    if name == "wiki" or (repo / "scripts" / "wiki_doctor.py").is_file():
        return "wiki"
    if (repo / "src" / "suture_scoring").is_dir():
        return "scoring"
    if (repo / "server" / "app").is_dir() and (repo / "src").is_dir():
        return "platform"
    if (repo / "backend" / "app").is_dir() and (repo / "frontend" / "src").is_dir():
        return "website"
    return name


def classify_path_for_docs_vs_code(rel_path: str) -> str:
    """Classify a repo-relative POSIX path as 'doc', 'code', or 'neutral'."""
    posix = rel_path.replace("\\", "/")
    while posix.startswith("./"):
        posix = posix[2:]
    posix = posix.lstrip("/")
    if posix in NEUTRAL_BRIDGE_PATHS:
        return "neutral"
    parts = PurePosixPath(posix).parts
    if not parts:
        return "code"
    first = parts[0]
    name = parts[-1]
    lower_name = name.lower()

    # Website runtime editorial content is runtime data, not engineering docs.
    if first == "content":
        return "code"
    if first in {"docs", "ISSUE_TEMPLATE", "profile"}:
        return "doc"
    if name in DOC_EXACT_NAMES:
        return "doc"
    if any(lower_name.endswith(ext) for ext in DOC_EXTENSIONS):
        return "doc"
    if lower_name.endswith(".md"):
        return "doc"
    return "code"


def check_hygiene(repo: Path, repo_name: str) -> list[Finding]:
    findings: list[Finding] = []
    tracked = git_tracked_files(repo)
    for rel in tracked:
        parts = PurePosixPath(rel).parts
        name = parts[-1]
        lower_name = name.lower()
        reasons: list[str] = []

        if lower_name == ".env" or (
            lower_name.startswith(".env.") and lower_name != ".env.example"
        ):
            reasons.append("env secret file")
        if any(fnmatch.fnmatchcase(lower_name, p) for p in KEY_PATTERNS):
            reasons.append("private key/cert")
        if any(fnmatch.fnmatchcase(lower_name, p) for p in DB_PATTERNS):
            reasons.append("local database")
        if any(fnmatch.fnmatchcase(lower_name, p) for p in VIDEO_PATTERNS):
            reasons.append("raw video file")
        if any(fnmatch.fnmatchcase(lower_name, p) for p in LATEX_AUX_PATTERNS):
            reasons.append("LaTeX auxiliary build file")
        if any(p.lower() == ".tmp" for p in parts):
            reasons.append("scratch .tmp artifact")
        if any(p.lower() == ".claude" for p in parts):
            reasons.append("local .claude tooling artifact")
        if lower_name in FORBIDDEN_FILENAMES or lower_name.startswith("untitled."):
            reasons.append("disposable/forbidden filename")

        if reasons:
            findings.append(
                Finding(
                    check="hygiene",
                    severity="error",
                    repo=repo_name,
                    path=rel,
                    message=f"Forbidden tracked file ({', '.join(reasons)}).",
                    fixable=False,
                )
            )

    tmp_dir = repo / ".tmp"
    if tmp_dir.is_dir():
        stray = [
            p.name
            for p in tmp_dir.iterdir()
            if p.name not in {".gitkeep", "worktrees"}
        ]
        if stray:
            findings.append(
                Finding(
                    check="hygiene",
                    severity="warning",
                    repo=repo_name,
                    path=".tmp",
                    message=f"Leftover ephemeral items in .tmp/: {', '.join(sorted(stray))}",
                    fixable=True,
                )
            )

    gitignore = repo / ".gitignore"
    if not gitignore.is_file():
        findings.append(
            Finding(
                check="hygiene",
                severity="warning",
                repo=repo_name,
                path=".gitignore",
                message="Missing .gitignore file.",
                fixable=True,
            )
        )
    else:
        lines = {
            line.strip()
            for line in gitignore.read_text(encoding="utf-8", errors="ignore").splitlines()
            if line.strip() and not line.strip().startswith("#")
        }
        missing = [tok for tok in REQUIRED_GITIGNORE_TOKENS if tok not in lines]
        if missing:
            findings.append(
                Finding(
                    check="hygiene",
                    severity="warning",
                    repo=repo_name,
                    path=".gitignore",
                    message=f".gitignore missing baseline patterns: {', '.join(missing)}",
                    fixable=True,
                )
            )

    return findings


def check_line_endings(repo: Path, repo_name: str) -> list[Finding]:
    gitattributes = repo / ".gitattributes"
    if not gitattributes.is_file():
        return [
            Finding(
                check="line-endings",
                severity="warning",
                repo=repo_name,
                path=".gitattributes",
                message="Missing .gitattributes with `* text=auto eol=lf` (prevents WSL/Windows CRLF churn).",
                fixable=True,
            )
        ]
    content = gitattributes.read_text(encoding="utf-8", errors="ignore")
    if "eol=lf" not in content:
        return [
            Finding(
                check="line-endings",
                severity="warning",
                repo=repo_name,
                path=".gitattributes",
                message=".gitattributes does not declare `eol=lf` text normalization.",
                fixable=True,
            )
        ]
    return []


def check_docs_vs_code(
    repo: Path,
    repo_name: str,
    base_ref: str,
    branch_name: str | None = None,
) -> list[Finding]:
    raw = _git_output(repo, ["diff", "--name-only", f"{base_ref}...HEAD"])
    if raw is None:
        return [
            Finding(
                check="docs-vs-code",
                severity="error",
                repo=repo_name,
                message=f"Could not compute git diff against base ref '{base_ref}'.",
            )
        ]
    changed = [line.strip() for line in raw.splitlines() if line.strip()]
    if not changed:
        return []

    doc_files: list[str] = []
    code_files: list[str] = []
    for rel in changed:
        kind = classify_path_for_docs_vs_code(rel)
        if kind == "doc":
            doc_files.append(rel)
        elif kind == "code":
            code_files.append(rel)

    resolved_branch = branch_name
    if not resolved_branch:
        head_ref = _git_output(repo, ["rev-parse", "--abbrev-ref", "HEAD"])
        resolved_branch = head_ref.strip() if head_ref else ""

    findings: list[Finding] = []
    if doc_files and code_files:
        findings.append(
            Finding(
                check="docs-vs-code",
                severity="error",
                repo=repo_name,
                message=(
                    "Branch mixes documentation and code changes. "
                    f"Docs ({len(doc_files)}): {', '.join(doc_files[:5])}; "
                    f"Code ({len(code_files)}): {', '.join(code_files[:5])}."
                ),
            )
        )
    elif resolved_branch.startswith("docs/") and code_files:
        findings.append(
            Finding(
                check="docs-vs-code",
                severity="error",
                repo=repo_name,
                message=(
                    f"Branch '{resolved_branch}' is a docs/* branch but modifies code files: "
                    f"{', '.join(code_files[:5])}."
                ),
            )
        )
    elif (
        resolved_branch
        and not resolved_branch.startswith("docs/")
        and resolved_branch not in {"main", "HEAD"}
        and doc_files
        and not code_files
    ):
        findings.append(
            Finding(
                check="docs-vs-code",
                severity="warning",
                repo=repo_name,
                message=(
                    f"Docs-only change on non-docs branch '{resolved_branch}'. "
                    "Prefer a `docs/<topic>` branch name."
                ),
            )
        )

    return findings


def check_pr_summary(pr_body: str, repo_name: str = "pr") -> list[Finding]:
    findings: list[Finding] = []
    cleaned = HTML_COMMENT_RE.sub("", pr_body).strip()
    if not cleaned:
        return [
            Finding(
                check="pr-summary",
                severity="error",
                repo=repo_name,
                message="PR body is empty; top `## 变更摘要（中文）` block is required.",
            )
        ]

    lines = [line.strip() for line in cleaned.splitlines() if line.strip()]
    first_line = lines[0] if lines else ""
    if not re.match(r"^##\s*变更摘要（中文", first_line):
        findings.append(
            Finding(
                check="pr-summary",
                severity="error",
                repo=repo_name,
                message=(
                    "PR body must begin with `## 变更摘要（中文）` at the very top "
                    f"(found: {first_line[:60]!r})."
                ),
            )
        )
        return findings

    # Collect summary text until next markdown section heading or horizontal rule
    summary_lines: list[str] = []
    for raw_line in cleaned.splitlines()[1:]:
        stripped = raw_line.strip()
        if stripped.startswith("## ") or stripped == "---":
            break
        summary_lines.append(raw_line)
    summary_text = "\n".join(summary_lines).strip()

    cjk_count = len(CJK_RE.findall(summary_text))
    if cjk_count < 30:
        findings.append(
            Finding(
                check="pr-summary",
                severity="error",
                repo=repo_name,
                message=(
                    f"Top Chinese summary is too short ({cjk_count} CJK chars; require >= 30 "
                    "plain-Chinese characters explaining what, why, scope, and verification)."
                ),
            )
        )

    if RAW_GIT_LOG_RE.search(summary_text):
        findings.append(
            Finding(
                check="pr-summary",
                severity="error",
                repo=repo_name,
                message="Top Chinese summary appears to contain raw `git log` commit hashes.",
            )
        )

    if UNFILLED_CLOSES_RE.search(cleaned):
        findings.append(
            Finding(
                check="pr-summary",
                severity="error",
                repo=repo_name,
                message="Unfilled `- Closes #` placeholder found in PR body; link an Issue number.",
            )
        )

    return findings


def _is_runtime_scannable(rel: str) -> bool:
    posix = rel.replace("\\", "/")
    parts = PurePosixPath(posix).parts
    if not parts:
        return False
    if any(p in {"tests", "test", "tools", "docs", "node_modules", ".venv"} for p in parts):
        return False
    name = parts[-1]
    lower = name.lower()
    if lower.startswith("dockerfile") or lower.startswith("docker-compose"):
        return True
    return PurePosixPath(lower).suffix in {".py", ".js", ".jsx", ".mjs", ".ts", ".tsx"}


def check_decoupling(repo: Path, repo_name: str, repo_kind: str) -> list[Finding]:
    findings: list[Finding] = []
    tracked = git_tracked_files(repo)

    for rel in tracked:
        if not _is_runtime_scannable(rel):
            continue
        full = repo / rel
        if not full.is_file():
            continue
        try:
            text = full.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue

        non_comment_text = "\n".join(
            line
            for line in text.splitlines()
            if not line.lstrip().startswith(("#", "//", "*"))
        )
        for pattern, label in HOST_PATH_PATTERNS:
            if pattern.search(non_comment_text):
                findings.append(
                    Finding(
                        check="decoupling",
                        severity="error",
                        repo=repo_name,
                        path=rel,
                        message=f"Potential host/secret leakage detected: {label}.",
                    )
                )
        for pattern, label in SECRET_TOKEN_PATTERNS:
            if pattern.search(text):
                findings.append(
                    Finding(
                        check="decoupling",
                        severity="error",
                        repo=repo_name,
                        path=rel,
                        message=f"Potential host/secret leakage detected: {label}.",
                    )
                )

        if repo_kind in {"platform", "website"} and rel.endswith(".py"):
            if SCORING_IMPORT_RE.search(text):
                findings.append(
                    Finding(
                        check="decoupling",
                        severity="error",
                        repo=repo_name,
                        path=rel,
                        message="Cross-repo Python import of `suture_scoring` is forbidden; use HTTP JSON v1 contract.",
                    )
                )

        if (
            (repo_kind == "platform" and rel.startswith("src/"))
            or (repo_kind == "website" and rel.startswith("frontend/src/"))
        ):
            if FRONTEND_BACKEND_IMPORT_RE.search(text):
                findings.append(
                    Finding(
                        check="decoupling",
                        severity="error",
                        repo=repo_name,
                        path=rel,
                        message="Frontend source must not import backend/server modules directly; use `/api/*` HTTP boundary.",
                    )
                )

    if repo_kind == "scoring":
        compose_path = repo / "docker-compose.yml"
        if compose_path.is_file():
            compose_text = compose_path.read_text(encoding="utf-8", errors="ignore")
            for match in PORT_9000_LINE_RE.finditer(compose_text):
                mapping = match.group(1)
                if not mapping.startswith("127.0.0.1:"):
                    findings.append(
                        Finding(
                            check="decoupling",
                            severity="error",
                            repo=repo_name,
                            path="docker-compose.yml",
                            message=(
                                f"Scoring port mapping `{mapping}` is not bound to `127.0.0.1:`; "
                                "scoring must remain internal-only."
                            ),
                        )
                    )

    return findings


def extract_config_env_vars(repo: Path, repo_kind: str) -> set[str]:
    found: set[str] = set()
    if repo_kind == "platform":
        cfg = repo / "server" / "app" / "config.py"
        if cfg.is_file():
            text = cfg.read_text(encoding="utf-8", errors="ignore")
            for m in re.finditer(r"""_env(?:_bool)?\(\s*["']([A-Z0-9_]+)["']""", text):
                found.add(f"SUTURE_{m.group(1)}")
    elif repo_kind == "scoring":
        cfg = repo / "src" / "suture_scoring" / "config.py"
        if cfg.is_file():
            text = cfg.read_text(encoding="utf-8", errors="ignore")
            for m in re.finditer(r"""\bget\(\s*["']((?:SCORING|VLM)_[A-Z0-9_]+)["']""", text):
                found.add(m.group(1))
    elif repo_kind == "website":
        cfg = repo / "backend" / "app" / "core" / "config.py"
        if cfg.is_file():
            text = cfg.read_text(encoding="utf-8", errors="ignore")
            for m in re.finditer(r"""os\.getenv\(\s*["']([A-Z0-9_]+)["']""", text):
                found.add(m.group(1))
    return found


def extract_env_example_keys(env_path: Path) -> set[str]:
    if not env_path.is_file():
        return set()
    keys: set[str] = set()
    for line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        m = re.match(r"^\s*#?\s*([A-Z][A-Z0-9_]+)\s*=", line)
        if m:
            keys.add(m.group(1))
    return keys


def check_env_sync(repo: Path, repo_name: str, repo_kind: str) -> list[Finding]:
    if repo_kind not in {"platform", "scoring", "website"}:
        return []
    findings: list[Finding] = []
    config_vars = extract_config_env_vars(repo, repo_kind)
    env_example = repo / ".env.example"
    if not env_example.is_file():
        return [
            Finding(
                check="env-sync",
                severity="error",
                repo=repo_name,
                path=".env.example",
                message="Missing root `.env.example` file.",
                fixable=True,
            )
        ]

    documented = extract_env_example_keys(env_example)
    missing = sorted(config_vars - documented)
    if missing:
        findings.append(
            Finding(
                check="env-sync",
                severity="warning",
                repo=repo_name,
                path=".env.example",
                message=f"Env vars read in config.py but undocumented in .env.example: {', '.join(missing)}",
                fixable=True,
            )
        )

    if repo_kind == "platform":
        server_env = repo / "server" / ".env.example"
        if server_env.is_file():
            server_doc = extract_env_example_keys(server_env)
            missing_server = sorted(config_vars - server_doc)
            if missing_server:
                findings.append(
                    Finding(
                        check="env-sync",
                        severity="warning",
                        repo=repo_name,
                        path="server/.env.example",
                        message=f"Env vars undocumented in server/.env.example: {', '.join(missing_server)}",
                        fixable=True,
                    )
                )

    return findings


def _extract_website_backend_widget_ids(repo: Path) -> set[str]:
    ids: set[str] = set()
    widgets_dir = repo / "backend" / "app" / "modules" / "widgets"
    if not widgets_dir.is_dir():
        return ids
    for py_file in sorted(widgets_dir.glob("*.py")):
        text = py_file.read_text(encoding="utf-8", errors="ignore")
        for m in re.finditer(
            r"""WidgetDescriptor\([^)]*?\bid\s*=\s*["']([^"']+)["']""",
            text,
            re.DOTALL,
        ):
            ids.add(m.group(1))
    return ids


def _extract_website_frontend_widget_ids(repo: Path) -> set[str]:
    reg = repo / "frontend" / "src" / "widgets" / "registry.js"
    if not reg.is_file():
        return set()
    text = reg.read_text(encoding="utf-8", errors="ignore")
    block_match = re.search(r"WIDGET_REGISTRY\s*=\s*\{(.*?)\}", text, re.DOTALL)
    if not block_match:
        return set()
    body = block_match.group(1)
    return set(re.findall(r"""["']([a-z0-9_-]+)["']\s*:""", body))


def check_registries(repo: Path, repo_name: str, repo_kind: str) -> list[Finding]:
    findings: list[Finding] = []

    if repo_kind == "platform":
        demo_reg = repo / "server" / "demo" / "registry.json"
        if demo_reg.is_file():
            try:
                data = json.loads(demo_reg.read_text(encoding="utf-8"))
                for rec in data.get("recordings", []):
                    ann = rec.get("annotation")
                    if ann and not (repo / "server" / "demo" / ann).is_file():
                        findings.append(
                            Finding(
                                check="registries",
                                severity="error",
                                repo=repo_name,
                                path="server/demo/registry.json",
                                message=f"Demo recording `{rec.get('id')}` references missing annotation `{ann}`.",
                            )
                        )
            except json.JSONDecodeError as exc:
                findings.append(
                    Finding(
                        check="registries",
                        severity="error",
                        repo=repo_name,
                        path="server/demo/registry.json",
                        message=f"Invalid JSON in demo registry: {exc}",
                    )
                )

        providers_init = repo / "server" / "app" / "providers" / "__init__.py"
        if providers_init.is_file() and (repo / "server" / "app" / "providers" / "registry.py").is_file():
            text = providers_init.read_text(encoding="utf-8", errors="ignore")
            for required_key in ("mock", "http", "demo", "template"):
                if f'"{required_key}"' not in text and f"'{required_key}'" not in text:
                    findings.append(
                        Finding(
                            check="registries",
                            severity="error",
                            repo=repo_name,
                            path="server/app/providers/__init__.py",
                            message=f"Expected built-in provider key `{required_key}` is not registered.",
                        )
                    )

    elif repo_kind == "scoring":
        eng_reg = repo / "src" / "suture_scoring" / "engines" / "registry.py"
        if eng_reg.is_file():
            text = eng_reg.read_text(encoding="utf-8", errors="ignore")
            if '"vlm_events"' not in text and "'vlm_events'" not in text:
                findings.append(
                    Finding(
                        check="registries",
                        severity="error",
                        repo=repo_name,
                        path="src/suture_scoring/engines/registry.py",
                        message="Default scoring engine `vlm_events` is not registered.",
                    )
                )
        prompts_dir = repo / "prompts"
        if not prompts_dir.is_dir() or not list(prompts_dir.glob("*.txt")):
            findings.append(
                Finding(
                    check="registries",
                    severity="error",
                    repo=repo_name,
                    path="prompts",
                    message="No decoupled prompt templates (`*.txt`) found under `prompts/`.",
                )
            )

    elif repo_kind == "website":
        backend_ids = _extract_website_backend_widget_ids(repo)
        frontend_ids = _extract_website_frontend_widget_ids(repo)
        if backend_ids or frontend_ids:
            missing_in_frontend = sorted(backend_ids - frontend_ids)
            missing_in_backend = sorted(frontend_ids - backend_ids)
            if missing_in_frontend:
                findings.append(
                    Finding(
                        check="registries",
                        severity="error",
                        repo=repo_name,
                        path="frontend/src/widgets/registry.js",
                        message=(
                            "Backend widgets missing in frontend WIDGET_REGISTRY: "
                            f"{', '.join(missing_in_frontend)}."
                        ),
                    )
                )
            if missing_in_backend:
                findings.append(
                    Finding(
                        check="registries",
                        severity="error",
                        repo=repo_name,
                        path="backend/app/modules/widgets",
                        message=(
                            "Frontend widgets missing in backend WIDGET_CATALOG: "
                            f"{', '.join(missing_in_backend)}."
                        ),
                    )
                )

    return findings


def load_golden_contract(contracts_path: Path | None = None) -> dict[str, Any] | None:
    if contracts_path is None:
        contracts_path = (
            Path(__file__).resolve().parents[2]
            / "contracts"
            / "scoring-result.v1.golden.json"
        )
    if not contracts_path.is_file():
        return None
    return json.loads(contracts_path.read_text(encoding="utf-8"))


def check_contracts(
    repo: Path,
    repo_name: str,
    repo_kind: str,
    golden: dict[str, Any] | None,
) -> list[Finding]:
    if golden is None or repo_kind not in {"scoring", "platform"}:
        return []
    findings: list[Finding] = []
    dim_keys: list[str] = list(golden.get("dimensionKeys", []))
    scoring_stages: list[str] = list(golden.get("scoringStages", []))
    optional_fields: list[str] = list(golden.get("optionalTopLevelFields", []))

    if repo_kind == "scoring":
        schemas = repo / "src" / "suture_scoring" / "schemas.py"
        if schemas.is_file():
            text = schemas.read_text(encoding="utf-8", errors="ignore")
            for key in dim_keys:
                if f'"{key}"' not in text:
                    findings.append(
                        Finding(
                            check="contracts",
                            severity="error",
                            repo=repo_name,
                            path="src/suture_scoring/schemas.py",
                            message=f"Canonical dimension key `{key}` missing in DimensionKey schema.",
                        )
                    )
            for stage in scoring_stages:
                if f'"{stage}"' not in text:
                    findings.append(
                        Finding(
                            check="contracts",
                            severity="error",
                            repo=repo_name,
                            path="src/suture_scoring/schemas.py",
                            message=f"Canonical scoring stage `{stage}` missing in StageName schema.",
                        )
                    )
            for opt_field in optional_fields:
                if not re.search(rf"\b{re.escape(opt_field)}\s*:", text):
                    findings.append(
                        Finding(
                            check="contracts",
                            severity="error",
                            repo=repo_name,
                            path="src/suture_scoring/schemas.py",
                            message=(
                                f"ScoringResultV1 is missing canonical optional field `{opt_field}` "
                                "(cross-repo contract drift with platform)."
                            ),
                        )
                    )

    elif repo_kind == "platform":
        dims_py = repo / "server" / "app" / "providers" / "dimensions.py"
        if dims_py.is_file():
            text = dims_py.read_text(encoding="utf-8", errors="ignore")
            for key in dim_keys:
                if f'key="{key}"' not in text:
                    findings.append(
                        Finding(
                            check="contracts",
                            severity="error",
                            repo=repo_name,
                            path="server/app/providers/dimensions.py",
                            message=f"Canonical dimension key `{key}` missing in DIMENSIONS.",
                        )
                    )

        base_py = repo / "server" / "app" / "providers" / "base.py"
        status_js = repo / "src" / "api" / "sessionStatus.js"
        for stage_file, rel_label in (
            (base_py, "server/app/providers/base.py"),
            (status_js, "src/api/sessionStatus.js"),
        ):
            if stage_file.is_file():
                text = stage_file.read_text(encoding="utf-8", errors="ignore")
                for stage in scoring_stages:
                    if f'"{stage}"' not in text:
                        findings.append(
                            Finding(
                                check="contracts",
                                severity="error",
                                repo=repo_name,
                                path=rel_label,
                                message=f"Canonical scoring stage `{stage}` missing in {rel_label}.",
                            )
                        )

        contract_py = repo / "server" / "app" / "providers" / "scoring_contract.py"
        if contract_py.is_file():
            text = contract_py.read_text(encoding="utf-8", errors="ignore")
            schema_match = re.search(
                r"SCORING_RESULT_V1_JSON_SCHEMA\b.*?\n\}\n",
                text,
                re.DOTALL,
            )
            schema_block = schema_match.group(0) if schema_match else text
            for opt_field in optional_fields:
                if f'"{opt_field}"' not in schema_block:
                    findings.append(
                        Finding(
                            check="contracts",
                            severity="error",
                            repo=repo_name,
                            path="server/app/providers/scoring_contract.py",
                            message=(
                                f"SCORING_RESULT_V1_JSON_SCHEMA is missing canonical optional "
                                f"property `{opt_field}`."
                            ),
                        )
                    )

    return findings


def run_repo_checks(
    repo: Path,
    *,
    base_ref: str | None = None,
    branch_name: str | None = None,
    pr_body_path: Path | None = None,
    golden_contract: dict[str, Any] | None = None,
) -> Report:
    repo = repo.resolve()
    repo_kind = detect_repo_kind(repo)
    repo_name = repo.name
    report = Report(checked_repos=[repo_name])

    report.findings.extend(check_hygiene(repo, repo_name))
    report.findings.extend(check_line_endings(repo, repo_name))
    if base_ref:
        report.findings.extend(
            check_docs_vs_code(repo, repo_name, base_ref, branch_name=branch_name)
        )
    if pr_body_path is not None:
        if pr_body_path.is_file():
            report.findings.extend(
                check_pr_summary(pr_body_path.read_text(encoding="utf-8"), repo_name=repo_name)
            )
        else:
            report.findings.append(
                Finding(
                    check="pr-summary",
                    severity="error",
                    repo=repo_name,
                    path=str(pr_body_path),
                    message="PR body file does not exist.",
                )
            )
    report.findings.extend(check_decoupling(repo, repo_name, repo_kind))
    report.findings.extend(check_env_sync(repo, repo_name, repo_kind))
    report.findings.extend(check_registries(repo, repo_name, repo_kind))
    report.findings.extend(check_contracts(repo, repo_name, repo_kind, golden_contract))
    return report


def discover_umbrella_repos(umbrella_root: Path) -> list[Path]:
    code_dir = umbrella_root / "code"
    if not code_dir.is_dir():
        return []
    repos: list[Path] = []
    for child in sorted(code_dir.iterdir(), key=lambda p: p.name):
        if child.is_dir() and is_git_repo(child):
            repos.append(child)
    return repos


def run_umbrella_checks(
    umbrella_root: Path,
    *,
    golden_contract: dict[str, Any] | None = None,
) -> Report:
    umbrella_root = umbrella_root.resolve()
    repos = discover_umbrella_repos(umbrella_root)
    combined = Report()

    # Umbrella root must never be initialized as a Git repo
    if (umbrella_root / ".git").exists():
        combined.findings.append(
            Finding(
                check="hygiene",
                severity="error",
                repo="umbrella",
                path=".git",
                message="Umbrella root must NEVER be initialized as a Git repository.",
            )
        )

    umbrella_tmp = umbrella_root / ".tmp"
    if umbrella_tmp.is_dir():
        stray = [
            p.name
            for p in umbrella_tmp.iterdir()
            if p.name not in {".gitkeep", "worktrees"}
        ]
        if stray:
            combined.findings.append(
                Finding(
                    check="hygiene",
                    severity="warning",
                    repo="umbrella",
                    path=".tmp",
                    message=f"Leftover ephemeral items in umbrella .tmp/: {', '.join(sorted(stray))}",
                    fixable=True,
                )
            )

    for repo in repos:
        sub = run_repo_checks(repo, golden_contract=golden_contract)
        combined.checked_repos.extend(sub.checked_repos)
        combined.findings.extend(sub.findings)

    return combined
