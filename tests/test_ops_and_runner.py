"""Offline unit tests for snapshot, sync, deploy-check, smoke, debug, and doc-drift."""

from __future__ import annotations

import io
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
TOOLS_DIR = ROOT_DIR / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import eco_doctor  # noqa: E402
from suture_eco.checks import classify_path_for_docs_vs_code, detect_repo_kind  # noqa: E402
from suture_eco.doc_drift import check_repo_doc_drift, check_umbrella_doc_drift  # noqa: E402
from suture_eco.ops import (  # noqa: E402
    format_debug_markdown,
    run_debug_diagnostics,
    run_deploy_check,
    run_smoke_probes,
)
from suture_eco.runner import sync_repos  # noqa: E402
from suture_eco.snapshot import collect_umbrella_snapshot, format_snapshot_markdown  # noqa: E402


def _git(repo: Path, *args: str) -> str:
    res = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True
    )
    return res.stdout.strip()


def _init_repo(repo: Path) -> None:
    repo.mkdir(parents=True, exist_ok=True)
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "ci@sutureai.local")
    _git(repo, "config", "user.name", "SutureAI CI")


class _FakeHttpResponse:
    def __init__(self, status: int, payload: dict) -> None:
        self.status = status
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self) -> "_FakeHttpResponse":
        return self

    def __exit__(self, *_args: object) -> None:
        return None


class OpsAndRunnerTests(unittest.TestCase):
    def _build_mock_umbrella(self, root: Path) -> None:
        # platform
        p = root / "code" / "platform"
        _init_repo(p)
        (p / "server" / "app" / "providers").mkdir(parents=True)
        (p / "server" / "app" / "routers").mkdir(parents=True)
        (p / "src").mkdir(parents=True)
        (p / "docs").mkdir(parents=True)
        (p / "server" / "app" / "providers" / "__init__.py").write_text(
            'default_scoring_registry.register("http", fn)\n'
            'default_report_registry.register("template", fn)\n',
            encoding="utf-8",
        )
        (p / "server" / "app" / "routers" / "registry.py").write_text(
            'registry.register("sessions", r)\n', encoding="utf-8"
        )
        (p / "server" / "app" / "config.py").write_text(
            '_env("SCORING_PROVIDER", "http")\n_env("SCORING_URL", "http://127.0.0.1:9000")\n',
            encoding="utf-8",
        )
        (p / ".env.example").write_text(
            "SUTURE_SCORING_PROVIDER=http\nSUTURE_SCORING_URL=http://127.0.0.1:9000\n",
            encoding="utf-8",
        )
        (p / "docker-compose.yml").write_text(
            "services:\n  backend:\n    expose:\n      - '8000'\n", encoding="utf-8"
        )
        (p / "docs" / "extension-playbook.md").write_text(
            "Providers: http, template. Routers: sessions.\n", encoding="utf-8"
        )
        _git(p, "add", ".")
        _git(p, "commit", "-m", "init platform")

        # scoring
        s = root / "code" / "scoring"
        _init_repo(s)
        (s / "src" / "suture_scoring" / "engines").mkdir(parents=True)
        (s / "docs").mkdir(parents=True)
        (s / "src" / "suture_scoring" / "engines" / "registry.py").write_text(
            'registry.register("vlm_events", VlmEventsEngine)\n', encoding="utf-8"
        )
        (s / "src" / "suture_scoring" / "prompts.py").write_text(
            'registry.register("vlm_events_zh", "vlm_events_zh.txt")\n', encoding="utf-8"
        )
        (s / "src" / "suture_scoring" / "config.py").write_text(
            'get("SCORING_API_KEY")\nget("SCORING_ENABLE_DEBUG_UI")\n', encoding="utf-8"
        )
        (s / ".env.example").write_text(
            "SCORING_API_KEY=\nSCORING_ENABLE_DEBUG_UI=true\nSCORING_ENGINE=vlm_events\n",
            encoding="utf-8",
        )
        (s / "docker-compose.yml").write_text(
            'services:\n  scoring:\n    ports:\n      - "127.0.0.1:9000:9000"\n',
            encoding="utf-8",
        )
        (s / "docs" / "extension-playbook.md").write_text(
            "Engines: vlm_events.\n", encoding="utf-8"
        )
        _git(s, "add", ".")
        _git(s, "commit", "-m", "init scoring")

        # website
        w = root / "code" / "website"
        _init_repo(w)
        (w / "backend" / "app" / "core").mkdir(parents=True)
        (w / "backend" / "app" / "modules" / "widgets").mkdir(parents=True)
        (w / "frontend" / "src" / "widgets").mkdir(parents=True)
        (w / "frontend" / "src" / "sections").mkdir(parents=True)
        (w / "docs").mkdir(parents=True)
        (w / "backend" / "app" / "registry.py").write_text(
            'ModuleSpec(key="health", router=r)\n', encoding="utf-8"
        )
        (w / "backend" / "app" / "modules" / "widgets" / "registry.py").write_text(
            'WidgetDescriptor(id="report-preview", endpoint="/x")\n', encoding="utf-8"
        )
        (w / "frontend" / "src" / "widgets" / "registry.js").write_text(
            'export const WIDGET_REGISTRY = { "report-preview": Comp };\n', encoding="utf-8"
        )
        (w / "frontend" / "src" / "sections" / "registry.js").write_text(
            'export const DEFAULT_SECTION_ORDER = ["hero", "showcase"];\n', encoding="utf-8"
        )
        (w / "backend" / "app" / "core" / "config.py").write_text(
            'os.getenv("PUBLIC_PLATFORM_URL")\n', encoding="utf-8"
        )
        (w / ".env.example").write_text(
            "PUBLIC_PLATFORM_URL=https://platform.sutureai.example\n", encoding="utf-8"
        )
        (w / "docs" / "extension-playbook.md").write_text(
            "Modules: health. Widgets: report-preview. Sections: hero, showcase.\n",
            encoding="utf-8",
        )
        _git(w, "add", ".")
        _git(w, "commit", "-m", "init website")

    def test_snapshot_and_doc_drift_detects_undocumented_prompt_key(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._build_mock_umbrella(root)

            snap = collect_umbrella_snapshot(root)
            self.assertEqual(len(snap["repos"]), 3)
            md = format_snapshot_markdown(snap)
            self.assertIn("vlm_events_zh", md)
            self.assertIn("report-preview", md)

            # scoring extension-playbook omitted `vlm_events_zh`
            drift = check_repo_doc_drift(root / "code" / "scoring")
            self.assertTrue(any("vlm_events_zh" in f.message for f in drift))
            self.assertEqual(check_repo_doc_drift(root / "code" / "website"), [])

    def test_deploy_check_catches_split_node_prod_hazards_and_passes_when_fixed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._build_mock_umbrella(root)

            bad = run_deploy_check(root, role="all", env_mode="prod")
            msgs = "\n".join(f.message for f in bad.errors)
            self.assertIn("container loopback", msgs)
            self.assertIn("SUTURE_SCORING_API_KEY", msgs)
            self.assertIn("SCORING_ENABLE_DEBUG_UI=true", msgs)
            self.assertIn("PUBLIC_PLATFORM_URL", msgs)

            # Now configure clean split-node prod .env files
            p = root / "code" / "platform"
            (p / "docker-compose.yml").write_text(
                "services:\n  backend:\n    extra_hosts:\n      - 'host.docker.internal:host-gateway'\n",
                encoding="utf-8",
            )
            (p / ".env").write_text(
                "SUTURE_SCORING_PROVIDER=http\n"
                "SUTURE_SCORING_URL=http://host.docker.internal:9000\n"
                "SUTURE_SCORING_API_KEY=shared-token-123\n"
                "SUTURE_COOKIE_SECURE=1\n",
                encoding="utf-8",
            )
            (root / "code" / "website" / ".env").write_text(
                "PUBLIC_PLATFORM_URL=https://app.sutureai.org\n"
                "WEBSITE_CORS_ORIGINS=https://sutureai.org\n",
                encoding="utf-8",
            )
            (root / "code" / "scoring" / ".env").write_text(
                "SCORING_ENABLE_DEBUG_UI=false\n"
                "SCORING_API_KEY=shared-token-123\n"
                "SCORING_ENGINE=vlm_events\n"
                "VLM_API_KEY=vlm-secret-xyz\n"
                "VLM_MODEL=qwen-vl-max\n"
                "SCORING_CORS_ORIGINS=https://app.sutureai.org\n",
                encoding="utf-8",
            )
            good_cloud = run_deploy_check(root, role="cloud", env_mode="prod")
            self.assertEqual(good_cloud.errors, [])
            good_compute = run_deploy_check(root, role="compute", env_mode="prod")
            self.assertEqual(good_compute.errors, [])
            good_all = run_deploy_check(root, role="all", env_mode="prod")
            self.assertEqual(good_all.errors, [])

    def test_debug_sqlite_inspector_masks_secrets_and_smoke_probes_work(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._build_mock_umbrella(root)
            (root / "code" / "platform" / ".env").write_text(
                "SUTURE_SCORING_API_KEY=super-secret-value\n", encoding="utf-8"
            )
            (root / "code" / "scoring" / ".env").write_text(
                "SCORING_API_KEY=super-secret-value\nVLM_API_KEY=top-secret-vlm\n",
                encoding="utf-8",
            )

            # Seed mock failed records in SQLite
            p_db = root / "code" / "platform" / "data" / "app.db"
            p_db.parent.mkdir(parents=True)
            conn = sqlite3.connect(p_db)
            conn.execute(
                "CREATE TABLE training_sessions (id TEXT, task_id TEXT, status TEXT, stage TEXT, error TEXT, updated_at TEXT)"
            )
            conn.execute(
                "INSERT INTO training_sessions VALUES ('sess1', 'simple-suturing', 'failed', 'verify', 'Scoring timeout', '2026-12-26T10:00:00')"
            )
            conn.commit()
            conn.close()

            s_db = root / "code" / "scoring" / "data" / "jobs.db"
            s_db.parent.mkdir(parents=True)
            conn2 = sqlite3.connect(s_db)
            conn2.execute(
                "CREATE TABLE jobs (job_id TEXT, task_id TEXT, status TEXT, stage TEXT, error_json TEXT, updated_at TEXT)"
            )
            conn2.execute(
                """INSERT INTO jobs VALUES ('job1', 'simple-suturing', 'failed', 'segment_steps', '{"code":"vlm_timeout"}', '2026-12-26T10:01:00Z')"""
            )
            conn2.commit()
            conn2.close()

            def fake_opener(req, timeout=3.0):
                url = req.full_url
                if url.endswith("/api/health") or url.endswith("/api/v1/health"):
                    return _FakeHttpResponse(200, {"status": "ok"})
                if url.endswith("/v1/health"):
                    return _FakeHttpResponse(200, {"status": "ok", "ffmpegAvailable": True})
                if url.endswith("/v1/capabilities"):
                    return _FakeHttpResponse(200, {"schemaVersions": [1]})
                raise AssertionError(f"Unexpected URL: {url}")

            smoke = run_smoke_probes(
                platform_url="http://127.0.0.1:8000",
                website_url="http://127.0.0.1:8080",
                scoring_url="http://127.0.0.1:9000",
                scoring_api_key="super-secret-value",
                opener=fake_opener,
            )
            self.assertTrue(all(v["ok"] for v in smoke.values()))

            diag = run_debug_diagnostics(root, probe_http=True, opener=fake_opener)
            md = format_debug_markdown(diag)
            self.assertIn("sess1", md)
            self.assertIn("job1", md)
            self.assertIn("matched", md)
            self.assertNotIn("super-secret-value", md)
            self.assertNotIn("top-secret-vlm", md)

    def test_sync_skips_dirty_repos_and_cli_snapshot_exits_zero(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._build_mock_umbrella(root)
            dirty_repo = root / "code" / "website"
            (dirty_repo / "dirty.txt").write_text("uncommitted", encoding="utf-8")

            logs = sync_repos([dirty_repo], dry_run=True)
            self.assertTrue(any("[SKIP]" in ln and "uncommitted" in ln for ln in logs))

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = eco_doctor.main(["snapshot", "--umbrella", str(root), "--json"])
            self.assertEqual(rc, 0)
            parsed = json.loads(buf.getvalue())
            self.assertEqual(len(parsed["repos"]), 3)

    def test_wiki_repo_detection_bib_classification_snapshot_and_readonly_drift(self) -> None:
        self.assertEqual(classify_path_for_docs_vs_code("papers/refs.bib"), "doc")
        self.assertEqual(classify_path_for_docs_vs_code("CONTRIBUTING.md"), "doc")

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._build_mock_umbrella(root)
            wiki = root / "code" / "wiki"
            _init_repo(wiki)
            (wiki / "wiki").mkdir(parents=True)
            (wiki / "papers").mkdir(parents=True)
            (wiki / "wiki" / "INDEX.md").write_text("# Wiki Index\n", encoding="utf-8")
            (wiki / "papers" / "INDEX.md").write_text("# Papers Index\n", encoding="utf-8")
            _git(wiki, "add", ".")
            _git(wiki, "commit", "-m", "init wiki")

            self.assertEqual(detect_repo_kind(wiki), "wiki")
            snap = collect_umbrella_snapshot(root)
            wiki_entry = next(r for r in snap["repos"] if r["name"] == "wiki")
            self.assertEqual(wiki_entry["registries"]["wikiPages"], [])
            self.assertEqual(wiki_entry["registries"]["paperCards"], [])

            drift_report = check_umbrella_doc_drift(root)
            self.assertTrue(
                any(
                    f.repo == "wiki" and "never auto-generate" in f.message and not f.fixable
                    for f in drift_report.findings
                )
            )


if __name__ == "__main__":
    unittest.main()
