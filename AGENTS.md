# SutureAI-CN Organization Agent Constitution (L0 Index)

> **Audience**: All AI coding agents and human engineers operating in any `SutureAI-CN` repository.
> **Layered Loading Rule**: Read **only this L0 index** first, run the 1-second `snapshot` command below, and load only the exact L1/L2 document(s) needed for your task.

---

## 0. Fast-Start Anti-Repetition Protocol (Run First!)

Do **NOT** spend turns running broad `find` scans or improvising WSL/Windows venv commands:
1. Run `python3 code/.github/tools/eco_doctor.py snapshot --umbrella /mnt/f/ws-dev/systems/ar-suture-ai --markdown` once at task start to see all 4 repos' branches, ports, and registered extension keys in `< 1s`.
2. Run tests, frontend builds, and Docker Compose checks via `python3 code/.github/tools/eco_doctor.py run <test|build|compose|all> --repo <path>` (automatically handles WSL/Windows `.venv`/`node_modules` safely).
3. After PRs are merged on GitHub, run `python3 code/.github/tools/eco_doctor.py sync --umbrella /mnt/f/ws-dev/systems/ar-suture-ai` to fast-forward clean repos to `origin/main` and prune merged branches without touching dirty or open-PR branches.

---

## 1. Six Non-Negotiable Organization Invariants

1. **Top Plain-Chinese PR & Approval Header**: Every PR description and approval handoff MUST start at line 1 with `## 变更摘要（中文）` (2–5 plain-Chinese sentences: what changed, why, scope, and exact verification; never raw `git log`).
2. **Strict Docs-vs-Code Separation**: Documentation edits (`AGENTS.md`, `README.md`, `docs/**`, `ISSUE_TEMPLATE/**`, `*.md` outside runtime `content/`) MUST live on standalone `docs/<topic>` branches/PRs — NEVER mixed with functional code or CI PRs. Use `eco_doctor.py doc-drift` to catch undocumented code changes for follow-up `docs/*` PRs.
3. **Decoupling & Registry-First Extension**: Cross-repo communication uses versioned HTTP JSON contracts only (zero cross-repo imports or shared SQLite files). Frontend talks to backend strictly via `/api/*`. Add new capabilities via established registries (`ProviderRegistry`, `RouterRegistry`, `EngineRegistry`, `PromptRegistry`, `MODULE_SPECS`, `WidgetRegistry`, `WIDGET_REGISTRY`, `SECTION_REGISTRY`) instead of core-router `if/elif` chains.
4. **Docker-First Split-Node Topology & Zero Host Leakage**: Cloud node hosts `platform: 8000` and `website: 8080 -> :8010`; compute node hosts `scoring: 127.0.0.1:9000` (internal-only, accessed via authenticated tunnel/private network or `host.docker.internal:9000` in local Docker debug). Never commit `.env`, secrets, DBs, videos, `.tmp/`, or hardcoded local paths.
5. **Strict `main` & Issue-First Safety**: File/link an Issue (`Closes #<id>`), branch off `main`, use Conventional Commits. Agents MUST NOT force-push, push directly to `main`, or merge PRs without explicit human approval.
6. **Offline CI & Executable Pre-Flight Gate**: All CI/unit tests MUST remain 100% offline (zero paid VLM/LLM API calls). Every repo invokes `SutureAI-CN/.github/.github/workflows/reusable-eco-gate.yml@main` on PRs to `main`.
7. **Human-Curated Private Wiki (`SutureAI-CN/wiki`)**: `code/wiki` is a **private**, human-curated developer wiki & literature repository updated **manually after major milestones**. AI agents MUST NEVER autonomously generate, backfill, or modify `code/wiki` content during code tasks or patrols; only run read-only `doc-drift` reminders or execute explicit human-reviewed authoring/validation requests.

---

## 2. On-Demand L1 Specification Routing Table

Load **only** the file(s) matching your current task:

| When your task involves... | Read this L1 doc | Skip if... |
| :--- | :--- | :--- |
| Branching, dirty working trees, parallel worktrees, Docs-vs-Code boundaries, Issue/PR creation | [`docs/agents/git-and-pr-workflow.md`](./docs/agents/git-and-pr-workflow.md) | Pure read-only code Q&A |
| Adding providers, engines, prompts, routers, widgets, sections, or evolving `ScoringResult` v1 | [`docs/agents/architecture-and-registries.md`](./docs/agents/architecture-and-registries.md) | Pure CI or editorial copy edit |
| WSL + Windows dual-mount commands, Dockerfiles, Compose, `.gitattributes` | [`docs/agents/dual-env-and-docker.md`](./docs/agents/dual-env-and-docker.md) | Pure docs-only PR |
| Full-stack debugging, failed SQLite job diagnosis, split-node (`cloud` + `compute`) deploy pre-checks & smoke tests | [`docs/agents/debug-and-deployment.md`](./docs/agents/debug-and-deployment.md) | Pure unit-test or docs edit |
| On-demand ecosystem patrol, hygiene/contract/doc-drift audit, or bounded `--fix` (`eco-maintainer`) | [`docs/agents/maintainer-inspector-agent.md`](./docs/agents/maintainer-inspector-agent.md) | Regular scoped feature/fix task |

For repository-specific commands and step-by-step registry recipes, read the target repo's **L2** `AGENTS.md` and `docs/extension-playbook.md`.

---

## 3. Team & Agent Division of Labor

| Role | Scope | Trigger Mode | Primary Entrypoint |
| :--- | :--- | :--- | :--- |
| **Human Newcomer / Contributor** | Project walkthroughs, literature/dataset/product research, black-box testing & scoring verification, filing reproducible Issues, and 1-page Chinese briefings with reference links (**no core code editing**) | Horizontal `[Task]` / `good first issue` threads | [`CONTRIBUTING.md`](./CONTRIBUTING.md) |
| **Feature / Code Agent** | Core `feat/*`, `fix/*`, `refactor/*` engineering + offline tests (consuming verified human Issues & briefings) | On Lead task dispatch | L0 + `snapshot` + target L2 `AGENTS.md` & `extension-playbook.md` |
| **Docs Agent** | Standalone `docs/*` branches (guides, specs, `AGENTS.md`, templates) | On Lead task dispatch / `doc-drift` list | L0 + `git-and-pr-workflow.md` + `doc-drift` output |
| **Maintainer & Inspector Agent (`eco-maintainer`)** | Cross-repo patrol, boundary/registry/contract/doc-drift audits, bounded `--fix`, deploy-check | **Manual on-demand only** (no cron/bot schedules) | [`docs/agents/maintainer-inspector-agent.md`](./docs/agents/maintainer-inspector-agent.md) |

**Agent Collaboration Rules for Current Team Focus**:
1. **Lead + AI Agents Own Core Coding**: Treat human-filed verification Issues, video timestamp failure cases, and research briefings as high-priority upstream engineering inputs.
2. **Respect Non-Coding Newcomer Threads**: Never close, reject, or demand a code PR on a human newcomer `[Task]` / `good first issue` thread (their deliverables are Issue-comment briefings, attached reference links, and spawned Issues), and never overwrite human Issue comments.
3. **Human-Gated Knowledge Base**: Never auto-ingest newcomer research briefings into private `SutureAI-CN/wiki` unless explicitly instructed by the Lead Maintainer after milestone review.
