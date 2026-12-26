"""Split-node deployment pre-flight, live HTTP smoke probes, and full-stack debug diagnostics."""

from __future__ import annotations

import json
import re
import sqlite3
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, Literal

from suture_eco import Finding, Report
from suture_eco.checks import PORT_9000_LINE_RE, detect_repo_kind, discover_umbrella_repos

DeployRole = Literal["all", "cloud", "compute"]
EnvMode = Literal["dev", "prod"]

TRUTHY = frozenset({"1", "true", "yes", "on"})


def parse_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for raw in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in {"'", '"'}:
            val = val[1:-1]
        if key:
            values[key] = val
    return values


def load_effective_env(repo: Path) -> tuple[dict[str, str], str]:
    """Load effective settings from .env merged over .env.example (never exposing raw secrets)."""
    example = parse_env_file(repo / ".env.example")
    env_file = repo / ".env"
    if env_file.is_file():
        merged = dict(example)
        merged.update(parse_env_file(env_file))
        return merged, ".env"
    return example, ".env.example"


def mask_secret(value: str | None) -> str:
    cleaned = (value or "").strip()
    if not cleaned:
        return "<unset>"
    return f"<set: {len(cleaned)} chars>"


def _is_loopback_url(url: str) -> bool:
    return bool(re.match(r"^https?://(?:127\.0\.0\.1|localhost)(?::\d+)?(?:/|$)", url.strip(), re.IGNORECASE))


def _is_placeholder_url(url: str) -> bool:
    lower = url.strip().lower()
    if not lower:
        return True
    return ".example" in lower or "example.com" in lower or "example.org" in lower


def _select_repos_for_role(target: Path, role: DeployRole) -> list[tuple[Path, str]]:
    if (target / "code").is_dir():
        candidates = [(r, detect_repo_kind(r)) for r in discover_umbrella_repos(target)]
    else:
        candidates = [(target.resolve(), detect_repo_kind(target.resolve()))]

    allowed = {
        "all": {"platform", "scoring", "website"},
        "cloud": {"platform", "website"},
        "compute": {"scoring"},
    }[role]
    return [(r, k) for r, k in candidates if k in allowed]


def run_deploy_check(
    target: Path,
    *,
    role: DeployRole = "all",
    env_mode: EnvMode = "prod",
) -> Report:
    selected = _select_repos_for_role(target, role)
    report = Report(checked_repos=[r.name for r, _ in selected])
    envs: dict[str, dict[str, str]] = {}

    for repo, kind in selected:
        env, source = load_effective_env(repo)
        envs[kind] = env

        if env_mode == "prod" and source != ".env":
            report.findings.append(
                Finding(
                    check="deploy-check",
                    severity="warning",
                    repo=repo.name,
                    path=".env",
                    message="Production mode without local `.env`; inspecting defaults from `.env.example`.",
                )
            )

        compose_path = repo / "docker-compose.yml"
        compose_text = compose_path.read_text(encoding="utf-8", errors="ignore") if compose_path.is_file() else ""

        if kind == "platform":
            provider = env.get("SUTURE_SCORING_PROVIDER", "demo").strip().lower()
            fallback = env.get("SUTURE_DEMO_FALLBACK", "mock").strip().lower()
            uses_http = provider == "http" or (provider == "demo" and fallback == "http")
            scoring_url = env.get("SUTURE_SCORING_URL", "").strip()
            api_key = env.get("SUTURE_SCORING_API_KEY", "").strip()
            cookie_secure = env.get("SUTURE_COOKIE_SECURE", "0").strip().lower() in TRUTHY

            if uses_http:
                if not scoring_url:
                    report.findings.append(
                        Finding(
                            check="deploy-check",
                            severity="error",
                            repo=repo.name,
                            path=source,
                            message="HTTP scoring enabled but `SUTURE_SCORING_URL` is empty.",
                        )
                    )
                elif _is_loopback_url(scoring_url):
                    report.findings.append(
                        Finding(
                            check="deploy-check",
                            severity="error",
                            repo=repo.name,
                            path=source,
                            message=(
                                f"`SUTURE_SCORING_URL={scoring_url}` points to container loopback inside Docker; "
                                "use `http://host.docker.internal:9000` (local/tunnel) or the compute node's private endpoint."
                            ),
                        )
                    )
                if "host.docker.internal" in scoring_url and "host.docker.internal" not in compose_text:
                    report.findings.append(
                        Finding(
                            check="deploy-check",
                            severity="error",
                            repo=repo.name,
                            path="docker-compose.yml",
                            message="`SUTURE_SCORING_URL` uses `host.docker.internal`, but `docker-compose.yml` lacks `extra_hosts: host.docker.internal:host-gateway`.",
                        )
                    )
                if env_mode == "prod" and not api_key:
                    report.findings.append(
                        Finding(
                            check="deploy-check",
                            severity="error",
                            repo=repo.name,
                            path=source,
                            message="Production split-node HTTP scoring requires non-empty `SUTURE_SCORING_API_KEY`.",
                        )
                    )
            if env_mode == "prod" and not cookie_secure:
                report.findings.append(
                    Finding(
                        check="deploy-check",
                        severity="warning",
                        repo=repo.name,
                        path=source,
                        message="Production HTTPS deployment should set `SUTURE_COOKIE_SECURE=1`.",
                    )
                )

        elif kind == "website":
            pub_url = env.get("PUBLIC_PLATFORM_URL", "").strip()
            cors = env.get("WEBSITE_CORS_ORIGINS", "").strip()
            if env_mode == "prod" and _is_placeholder_url(pub_url):
                report.findings.append(
                    Finding(
                        check="deploy-check",
                        severity="error",
                        repo=repo.name,
                        path=source,
                        message=f"Production `PUBLIC_PLATFORM_URL` is missing or placeholder (`{pub_url or '<empty>'}`).",
                    )
                )
            if env_mode == "prod" and ("localhost" in cors or "127.0.0.1" in cors or cors == "*"):
                report.findings.append(
                    Finding(
                        check="deploy-check",
                        severity="warning",
                        repo=repo.name,
                        path=source,
                        message="`WEBSITE_CORS_ORIGINS` includes localhost or `*` in production mode.",
                    )
                )

        elif kind == "scoring":
            for m in PORT_9000_LINE_RE.finditer(compose_text):
                if not m.group(1).startswith("127.0.0.1:"):
                    report.findings.append(
                        Finding(
                            check="deploy-check",
                            severity="error",
                            repo=repo.name,
                            path="docker-compose.yml",
                            message=f"Scoring port `{m.group(1)}` must bind strictly to `127.0.0.1:` (use SSH tunnel or VPN across nodes).",
                        )
                    )
            debug_ui = env.get("SCORING_ENABLE_DEBUG_UI", "false").strip().lower() in TRUTHY
            api_key = env.get("SCORING_API_KEY", "").strip()
            engine = env.get("SCORING_ENGINE", "vlm_events").strip()
            vlm_key = env.get("VLM_API_KEY", "").strip()
            vlm_model = env.get("VLM_MODEL", "").strip()
            cors = env.get("SCORING_CORS_ORIGINS", "*").strip()

            if env_mode == "prod" and debug_ui:
                report.findings.append(
                    Finding(
                        check="deploy-check",
                        severity="error",
                        repo=repo.name,
                        path=source,
                        message="`SCORING_ENABLE_DEBUG_UI=true` is forbidden in production.",
                    )
                )
            if env_mode == "prod" and not api_key:
                report.findings.append(
                    Finding(
                        check="deploy-check",
                        severity="error",
                        repo=repo.name,
                        path=source,
                        message="Production compute node MUST set non-empty `SCORING_API_KEY` for Bearer auth.",
                    )
                )
            if env_mode == "prod" and engine == "vlm_events" and (not vlm_key or not vlm_model):
                report.findings.append(
                    Finding(
                        check="deploy-check",
                        severity="error",
                        repo=repo.name,
                        path=source,
                        message="Engine `vlm_events` requires both `VLM_API_KEY` and `VLM_MODEL` in production.",
                    )
                )
            if env_mode == "prod" and cors == "*":
                report.findings.append(
                    Finding(
                        check="deploy-check",
                        severity="warning",
                        repo=repo.name,
                        path=source,
                        message="Restrict `SCORING_CORS_ORIGINS` instead of `*` in production.",
                    )
                )

    if "platform" in envs and "scoring" in envs:
        p_key = envs["platform"].get("SUTURE_SCORING_API_KEY", "").strip()
        s_key = envs["scoring"].get("SCORING_API_KEY", "").strip()
        if (p_key or s_key) and p_key != s_key:
            report.findings.append(
                Finding(
                    check="deploy-check",
                    severity="error",
                    repo="cross-service",
                    message=(
                        "API key mismatch between platform (`SUTURE_SCORING_API_KEY`) and "
                        "scoring (`SCORING_API_KEY`)."
                    ),
                )
            )

    return report


def _http_get_json(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    timeout_s: float = 3.0,
    opener: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    req = urllib.request.Request(url, headers=headers or {}, method="GET")
    open_fn = opener or urllib.request.urlopen
    try:
        with open_fn(req, timeout=timeout_s) as resp:
            status_code = getattr(resp, "status", 200)
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                body = json.loads(raw) if raw else {}
            except json.JSONDecodeError:
                body = {"raw": raw[:200]}
            return {"reachable": True, "httpStatus": status_code, "body": body}
    except urllib.error.HTTPError as exc:
        return {"reachable": True, "httpStatus": exc.code, "error": str(exc.reason)}
    except Exception as exc:
        return {"reachable": False, "httpStatus": None, "error": str(exc)}


def run_smoke_probes(
    *,
    platform_url: str | None = None,
    website_url: str | None = None,
    scoring_url: str | None = None,
    scoring_api_key: str | None = None,
    timeout_s: float = 3.0,
    opener: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    results: dict[str, Any] = {}
    if platform_url:
        base = platform_url.rstrip("/")
        res = _http_get_json(f"{base}/api/health", timeout_s=timeout_s, opener=opener)
        res["ok"] = res.get("httpStatus") == 200 and res.get("body", {}).get("status") == "ok"
        results["platform"] = res
    if website_url:
        base = website_url.rstrip("/")
        res = _http_get_json(f"{base}/api/v1/health", timeout_s=timeout_s, opener=opener)
        res["ok"] = res.get("httpStatus") == 200 and res.get("body", {}).get("status") == "ok"
        results["website"] = res
    if scoring_url:
        base = scoring_url.rstrip("/")
        health = _http_get_json(f"{base}/v1/health", timeout_s=timeout_s, opener=opener)
        headers = {"Authorization": f"Bearer {scoring_api_key}"} if scoring_api_key else {}
        caps = _http_get_json(
            f"{base}/v1/capabilities", headers=headers, timeout_s=timeout_s, opener=opener
        )
        health_ok = health.get("httpStatus") == 200 and health.get("body", {}).get("status") in {
            "ok",
            "degraded",
        }
        caps_ok = caps.get("httpStatus") == 200 and 1 in (caps.get("body", {}).get("schemaVersions") or [])
        results["scoring"] = {
            "ok": health_ok and caps_ok,
            "health": health,
            "capabilities": caps,
        }
    return results


def inspect_platform_failed_sessions(db_path: Path, limit: int = 5) -> list[dict[str, Any]]:
    if not db_path.is_file():
        return []
    uri = f"file:{db_path.resolve().as_posix()}?mode=ro"
    try:
        conn = sqlite3.connect(uri, uri=True, timeout=2.0)
        conn.row_factory = sqlite3.Row
        try:
            rows = conn.execute(
                """
                SELECT id, task_id, stage, error, updated_at
                FROM training_sessions
                WHERE status = 'failed'
                ORDER BY updated_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()
    except sqlite3.Error as exc:
        return [{"error": f"SQLite read error: {exc}"}]


def inspect_scoring_failed_jobs(db_path: Path, limit: int = 5) -> list[dict[str, Any]]:
    if not db_path.is_file():
        return []
    uri = f"file:{db_path.resolve().as_posix()}?mode=ro"
    try:
        conn = sqlite3.connect(uri, uri=True, timeout=2.0)
        conn.row_factory = sqlite3.Row
        try:
            rows = conn.execute(
                """
                SELECT job_id, task_id, stage, error_json, updated_at
                FROM jobs
                WHERE status = 'failed'
                ORDER BY updated_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            out: list[dict[str, Any]] = []
            for r in rows:
                item = dict(r)
                if item.get("error_json"):
                    try:
                        item["error"] = json.loads(item["error_json"])
                    except json.JSONDecodeError:
                        item["error"] = item["error_json"]
                item.pop("error_json", None)
                out.append(item)
            return out
        finally:
            conn.close()
    except sqlite3.Error as exc:
        return [{"error": f"SQLite read error: {exc}"}]


def run_debug_diagnostics(
    umbrella_root: Path,
    *,
    probe_http: bool = True,
    timeout_s: float = 2.0,
    opener: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    umbrella_root = umbrella_root.resolve()
    code_dir = umbrella_root / "code"
    p_repo = code_dir / "platform"
    s_repo = code_dir / "scoring"
    w_repo = code_dir / "website"

    p_env, p_src = load_effective_env(p_repo) if p_repo.is_dir() else ({}, "missing")
    s_env, s_src = load_effective_env(s_repo) if s_repo.is_dir() else ({}, "missing")
    w_env, w_src = load_effective_env(w_repo) if w_repo.is_dir() else ({}, "missing")

    p_port = p_env.get("PLATFORM_HOST_PORT", "8000")
    w_port = w_env.get("WEBSITE_HOST_PORT", "8080")
    s_port = s_env.get("SCORING_HOST_PORT", "9000")

    probes = (
        run_smoke_probes(
            platform_url=f"http://127.0.0.1:{p_port}",
            website_url=f"http://127.0.0.1:{w_port}",
            scoring_url=f"http://127.0.0.1:{s_port}",
            scoring_api_key=s_env.get("SCORING_API_KEY") or None,
            timeout_s=timeout_s,
            opener=opener,
        )
        if probe_http
        else {}
    )

    p_key = p_env.get("SUTURE_SCORING_API_KEY", "").strip()
    s_key = s_env.get("SCORING_API_KEY", "").strip()
    key_status = (
        "both_unset"
        if (not p_key and not s_key)
        else ("matched" if p_key == s_key else "MISMATCH")
    )

    return {
        "configSummary": {
            "platform": {
                "envSource": p_src,
                "scoringProvider": p_env.get("SUTURE_SCORING_PROVIDER", "demo"),
                "demoFallback": p_env.get("SUTURE_DEMO_FALLBACK", "mock"),
                "scoringUrl": p_env.get("SUTURE_SCORING_URL", ""),
                "scoringApiKey": mask_secret(p_key),
            },
            "scoring": {
                "envSource": s_src,
                "engine": s_env.get("SCORING_ENGINE", "vlm_events"),
                "debugUi": s_env.get("SCORING_ENABLE_DEBUG_UI", "false"),
                "apiKey": mask_secret(s_key),
                "vlmModel": s_env.get("VLM_MODEL", "") or "<unset>",
                "vlmApiKey": mask_secret(s_env.get("VLM_API_KEY")),
            },
            "website": {
                "envSource": w_src,
                "publicPlatformUrl": w_env.get("PUBLIC_PLATFORM_URL", ""),
            },
            "crossServiceApiKeyMatch": key_status,
        },
        "probes": probes,
        "failedRecords": {
            "platformSessions": inspect_platform_failed_sessions(p_repo / "data" / "app.db"),
            "scoringJobs": inspect_scoring_failed_jobs(s_repo / "data" / "jobs.db"),
        },
    }


def format_debug_markdown(diag: dict[str, Any]) -> str:
    cfg = diag["configSummary"]
    lines: list[str] = [
        "## 全栈联调与排障诊断（中文）",
        "",
        "### 1. 服务配置与跨服务联通核对（密钥已脱敏）",
        f"- **platform**（来源 `{cfg['platform']['envSource']}`）：provider=`{cfg['platform']['scoringProvider']}` / fallback=`{cfg['platform']['demoFallback']}` / `SUTURE_SCORING_URL={cfg['platform']['scoringUrl']}` / key=`{cfg['platform']['scoringApiKey']}`",
        f"- **scoring**（来源 `{cfg['scoring']['envSource']}`）：engine=`{cfg['scoring']['engine']}` / debugUI=`{cfg['scoring']['debugUi']}` / key=`{cfg['scoring']['apiKey']}` / VLM=`{cfg['scoring']['vlmModel']}` ({cfg['scoring']['vlmApiKey']})",
        f"- **website**（来源 `{cfg['website']['envSource']}`）：`PUBLIC_PLATFORM_URL={cfg['website']['publicPlatformUrl']}`",
        f"- **跨服务 API Key 一致性**：`{cfg['crossServiceApiKeyMatch']}`",
        "",
        "### 2. 本机服务存活探测",
    ]
    probes = diag.get("probes", {})
    if not probes:
        lines.append("- 已跳过 HTTP 探测。")
    else:
        for svc, info in probes.items():
            if svc == "scoring":
                h = info["health"]
                c = info["capabilities"]
                state = "在线" if info["ok"] else "不可达或未就绪"
                lines.append(
                    f"- **`scoring`**：{state}（`/v1/health` HTTP={h.get('httpStatus')}，`/v1/capabilities` HTTP={c.get('httpStatus')}）"
                )
            else:
                state = "在线" if info.get("ok") else f"未启动/不可达（{info.get('error') or info.get('httpStatus')}）"
                lines.append(f"- **`{svc}`**：{state}")

    lines.append("")
    lines.append("### 3. 最近失败记录只读诊断（SQLite）")
    p_fail = diag["failedRecords"]["platformSessions"]
    s_fail = diag["failedRecords"]["scoringJobs"]
    lines.append(f"- **platform 失败训练会话（最近 {len(p_fail)} 条）**：")
    if not p_fail:
        lines.append("  - 无失败记录（或本地尚无 `data/app.db`）。")
    else:
        for row in p_fail:
            lines.append(
                f"  - session=`{row.get('id', '?')}` task=`{row.get('task_id', '?')}` stage=`{row.get('stage')}` error={row.get('error')}"
            )
    lines.append(f"- **scoring 失败评分任务（最近 {len(s_fail)} 条）**：")
    if not s_fail:
        lines.append("  - 无失败记录（或本地尚无 `data/jobs.db`）。")
    else:
        for row in s_fail:
            lines.append(
                f"  - job=`{row.get('job_id', '?')}` task=`{row.get('task_id', '?')}` stage=`{row.get('stage')}` error={row.get('error')}"
            )
    return "\n".join(lines)
