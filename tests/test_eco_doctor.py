"""Offline unit tests for SutureAI-CN eco_doctor detectors, auto-fixers, and CLI."""

from __future__ import annotations

import io
import json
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
from suture_eco.checks import (  # noqa: E402
    check_contracts,
    check_decoupling,
    check_docs_vs_code,
    check_env_sync,
    check_hygiene,
    check_line_endings,
    check_pr_summary,
    check_registries,
    classify_path_for_docs_vs_code,
    load_golden_contract,
    run_umbrella_checks,
)
from suture_eco.fixes import apply_repo_fixes  # noqa: E402


def _git(repo: Path, *args: str) -> str:
    res = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=True,
    )
    return res.stdout.strip()


def _init_git_repo(repo: Path) -> None:
    repo.mkdir(parents=True, exist_ok=True)
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "ci@sutureai.local")
    _git(repo, "config", "user.name", "SutureAI CI")


class EcoDoctorTests(unittest.TestCase):
    def test_classify_docs_vs_code_rules(self) -> None:
        self.assertEqual(classify_path_for_docs_vs_code("AGENTS.md"), "doc")
        self.assertEqual(classify_path_for_docs_vs_code("docs/guide.md"), "doc")
        self.assertEqual(classify_path_for_docs_vs_code("ISSUE_TEMPLATE/bug.yml"), "doc")
        self.assertEqual(classify_path_for_docs_vs_code("content/updates/news.md"), "code")
        self.assertEqual(classify_path_for_docs_vs_code(".env.example"), "neutral")
        self.assertEqual(classify_path_for_docs_vs_code("server/.env.example"), "neutral")
        self.assertEqual(classify_path_for_docs_vs_code("src/app.py"), "code")

    def test_hygiene_blocks_secrets_db_videos_and_tmp(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "demo"
            _init_git_repo(repo)
            (repo / ".env").write_text("SECRET=1\n", encoding="utf-8")
            (repo / "app.db").write_bytes(b"sqlite")
            (repo / "clip.mp4").write_bytes(b"mp4")
            (repo / ".tmp").mkdir()
            (repo / ".tmp" / "scratch.txt").write_text("tmp\n", encoding="utf-8")
            _git(repo, "add", "-f", ".env", "app.db", "clip.mp4", ".tmp/scratch.txt")

            findings = check_hygiene(repo, "demo")
            error_paths = {f.path for f in findings if f.severity == "error"}
            self.assertEqual(error_paths, {".env", "app.db", "clip.mp4", ".tmp/scratch.txt"})

    def test_docs_vs_code_detects_mixed_branch(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "demo"
            _init_git_repo(repo)
            (repo / "README.md").write_text("# Demo\n", encoding="utf-8")
            (repo / "app.py").write_text("x = 1\n", encoding="utf-8")
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "init")

            _git(repo, "checkout", "-b", "feat/mixed")
            (repo / "README.md").write_text("# Updated\n", encoding="utf-8")
            (repo / "app.py").write_text("x = 2\n", encoding="utf-8")
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "mixed change")

            findings = check_docs_vs_code(repo, "demo", "main", branch_name="feat/mixed")
            self.assertTrue(any(f.severity == "error" and f.check == "docs-vs-code" for f in findings))

    def test_pr_summary_validates_top_chinese_block_and_closes_issue(self) -> None:
        valid_body = (
            "## 变更摘要（中文）\n\n"
            "本次 PR 新增了统一生态检测与修复工具，解决了多个子仓配置与契约漂移问题，"
            "并在本地通过全部离线单元测试和卫生检查。\n\n"
            "---\n\n"
            "- Closes #12\n"
        )
        self.assertEqual(check_pr_summary(valid_body), [])

        bad_english = "## Summary\nUpdated some files.\n- Closes #12\n"
        self.assertTrue(any(f.severity == "error" for f in check_pr_summary(bad_english)))

        unfilled_issue = (
            "## 变更摘要（中文）\n\n"
            "这是一段超过三十个汉字的中文摘要说明，用来验证缺失关联议题编号时是否能被准确拦截。\n\n"
            "- Closes #\n"
        )
        self.assertTrue(any("Closes #" in f.message for f in check_pr_summary(unfilled_issue)))

    def test_decoupling_catches_host_paths_cross_imports_and_exposed_scoring_port(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            scoring = Path(td) / "scoring"
            _init_git_repo(scoring)
            (scoring / "src" / "suture_scoring").mkdir(parents=True)
            (scoring / "src" / "suture_scoring" / "bad.py").write_text(
                '# Example comment path (e.g. C:\\Users\\alice\\clip.mp4) should not false-positive\n'
                'PATH = "/mnt/f/ws-dev/systems/ar-suture-ai"\n',
                encoding="utf-8",
            )
            (scoring / "docker-compose.yml").write_text(
                'services:\n  scoring:\n    ports:\n      - "9000:9000"\n',
                encoding="utf-8",
            )
            _git(scoring, "add", ".")
            findings = check_decoupling(scoring, "scoring", "scoring")
            messages = "\n".join(f.message for f in findings)
            self.assertNotIn("Windows user path", messages)
            self.assertIn("WSL mount workspace path", messages)
            self.assertIn("127.0.0.1:", messages)

            platform = Path(td) / "platform"
            _init_git_repo(platform)
            (platform / "server" / "app").mkdir(parents=True)
            (platform / "src").mkdir(parents=True)
            (platform / "server" / "app" / "x.py").write_text(
                "import suture_scoring\n", encoding="utf-8"
            )
            (platform / "src" / "bad.js").write_text(
                'import x from "../server/app/x.py";\n', encoding="utf-8"
            )
            _git(platform, "add", ".")
            p_findings = check_decoupling(platform, "platform", "platform")
            p_messages = "\n".join(f.message for f in p_findings)
            self.assertIn("suture_scoring", p_messages)
            self.assertIn("/api/*", p_messages)

    def test_registries_and_env_sync_and_contracts(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            website = Path(td) / "website"
            (website / "backend" / "app" / "core").mkdir(parents=True)
            (website / "backend" / "app" / "modules" / "widgets").mkdir(parents=True)
            (website / "frontend" / "src" / "widgets").mkdir(parents=True)
            (website / "backend" / "app" / "core" / "config.py").write_text(
                'os.getenv("WEBSITE_PORT")\nos.getenv("EXTRA_SECRET_FLAG")\n',
                encoding="utf-8",
            )
            (website / ".env.example").write_text("WEBSITE_PORT=8010\n", encoding="utf-8")
            (website / "backend" / "app" / "modules" / "widgets" / "router.py").write_text(
                'WidgetDescriptor(id="report-preview", endpoint="/x")\n'
                'WidgetDescriptor(id="orphan-widget", endpoint="/y")\n',
                encoding="utf-8",
            )
            (website / "frontend" / "src" / "widgets" / "registry.js").write_text(
                'export const WIDGET_REGISTRY = { "report-preview": Comp };\n',
                encoding="utf-8",
            )
            env_findings = check_env_sync(website, "website", "website")
            self.assertTrue(any("EXTRA_SECRET_FLAG" in f.message for f in env_findings))
            reg_findings = check_registries(website, "website", "website")
            self.assertTrue(any("orphan-widget" in f.message for f in reg_findings))

            scoring = Path(td) / "scoring"
            (scoring / "src" / "suture_scoring").mkdir(parents=True)
            (scoring / "src" / "suture_scoring" / "schemas.py").write_text(
                'DimensionKey = Literal["efficiency", "accuracy", "procedural_flow", "safety", "product_quality"]\n'
                'StageName = Literal["verify", "detect_instruments", "track_hands", "segment_steps", "score_dimensions"]\n'
                "class ScoringResultV1:\n    processingMs: int | None = None\n",
                encoding="utf-8",
            )
            golden = load_golden_contract()
            self.assertIsNotNone(golden)
            contract_findings = check_contracts(scoring, "scoring", "scoring", golden)
            self.assertTrue(any("notesZh" in f.message for f in contract_findings))

    def test_auto_fixes_and_cli_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            umbrella = Path(td) / "umbrella"
            repo = umbrella / "code" / "website"
            _init_git_repo(repo)
            (repo / "backend" / "app" / "core").mkdir(parents=True)
            (repo / "frontend" / "src").mkdir(parents=True)
            (repo / "backend" / "app" / "core" / "config.py").write_text(
                'os.getenv("WEBSITE_PORT")\nos.getenv("WEBSITE_EXTRA")\n',
                encoding="utf-8",
            )
            (repo / ".env.example").write_text("WEBSITE_PORT=8010\n", encoding="utf-8")
            (repo / ".tmp").mkdir()
            (repo / ".tmp" / "old.log").write_text("log", encoding="utf-8")

            self.assertTrue(check_line_endings(repo, "website"))
            actions = apply_repo_fixes(repo, dry_run=False, sync_env_stubs=True)
            self.assertTrue(actions)
            self.assertEqual(check_line_endings(repo, "website"), [])
            self.assertFalse((repo / ".tmp" / "old.log").exists())
            self.assertIn("WEBSITE_EXTRA=", (repo / ".env.example").read_text(encoding="utf-8"))

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = eco_doctor.main(["check", "--umbrella", str(umbrella), "--json"])
            self.assertEqual(rc, 0)
            payload = json.loads(buf.getvalue())
            self.assertEqual(payload["errorCount"], 0)
            self.assertEqual(payload["warningCount"], 0)

            umbrella_report = run_umbrella_checks(umbrella, golden_contract=load_golden_contract())
            self.assertEqual(umbrella_report.errors, [])


if __name__ == "__main__":
    unittest.main()
