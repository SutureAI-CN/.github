# SutureAI-CN Organization Agent Constitution (L0 Index)

> **Audience**: All AI coding agents and human engineers operating in any `SutureAI-CN` repository.
> **Layered Loading Rule**: Read **only this L0 index** first, then load the exact L1/L2 document(s) needed for your task from the routing table below. Never preload unrelated specs.

---

## 1. Six Non-Negotiable Organization Invariants

1. **Top Plain-Chinese PR & Approval Header**: Every PR description and approval handoff MUST start at line 1 with `## 变更摘要（中文）` (2–5 plain-Chinese sentences: what changed, why, scope, and exact verification; never raw `git log`).
2. **Strict Docs-vs-Code Separation**: Documentation edits (`AGENTS.md`, `README.md`, `docs/**`, `ISSUE_TEMPLATE/**`, `*.md` outside runtime `content/`) MUST live on standalone `docs/<topic>` branches/PRs — NEVER mixed with functional code or CI PRs.
3. **Decoupling & Registry-First Extension**: Cross-repo communication uses versioned HTTP JSON contracts only (zero cross-repo imports or shared SQLite files). Frontend talks to backend strictly via `/api/*`. Add new capabilities via established registries (`ProviderRegistry`, `RouterRegistry`, `EngineRegistry`, `PromptRegistry`, `MODULE_REGISTRY`, `WidgetRegistry`, `WIDGET_REGISTRY`, `SECTION_REGISTRY`) instead of core-router `if/elif` chains.
4. **Docker-First & Zero Host Leakage**: Port allocation is `platform: 8000`, `website: 8080 -> :8010`, `scoring: 127.0.0.1:9000` (internal-only). Never commit `.env`, secrets, DBs, videos, `.tmp/`, or hardcoded local paths (`C:\Users\`, `F:\ws-dev`, `/mnt/f/`).
5. **Issue-First & Hard Git Safety**: File/link an Issue (`Closes #<id>`), branch off `main` (or stack cleanly on an open PR base when dependent), use Conventional Commits. Agents MUST NOT force-push, push directly to `main`, or merge PRs without explicit human approval.
6. **Offline CI & Executable Pre-Flight Gate**: All CI/unit tests MUST remain 100% offline (zero paid VLM/LLM API calls). Run `eco_doctor.py` before opening any PR.

---

## 2. On-Demand L1 Specification Routing Table

Load **only** the file(s) matching your current task:

| When your task involves... | Read this L1 doc | Skip if... |
| :--- | :--- | :--- |
| Branching, dirty working trees, parallel worktrees, Docs-vs-Code boundaries, Issue/PR creation | [`docs/agents/git-and-pr-workflow.md`](./docs/agents/git-and-pr-workflow.md) | Pure read-only code Q&A |
| Adding providers, engines, prompts, routers, widgets, sections, or evolving `ScoringResult` v1 | [`docs/agents/architecture-and-registries.md`](./docs/agents/architecture-and-registries.md) | Pure CI or editorial copy edit |
| Running tests/builds on WSL + Windows dual-mount, Dockerfiles, Compose, `.gitattributes` | [`docs/agents/dual-env-and-docker.md`](./docs/agents/dual-env-and-docker.md) | Pure docs-only PR |
| Full-repo health patrol, hygiene/contract audit, bounded `--fix`, or filing `[Inspection]` issues | [`docs/agents/maintainer-inspector-agent.md`](./docs/agents/maintainer-inspector-agent.md) | Regular scoped feature/fix task |

For repository-specific commands and step-by-step registry recipes, read the target repo's **L2** `AGENTS.md` and `docs/extension-playbook.md`.

---

## 3. Agent Role Roster

| Role | Scope | Primary Entrypoint |
| :--- | :--- | :--- |
| **Feature / Code Agent** | Scoped `feat/*`, `fix/*`, `refactor/*` implementation + offline tests | L0 + target L2 `AGENTS.md` + `extension-playbook.md` |
| **Docs Agent** | Standalone `docs/*` branches (guides, specs, `AGENTS.md`, templates) | L0 + `git-and-pr-workflow.md` |
| **Maintainer & Inspector Agent (`eco-maintainer`)** | Cross-repo patrol, boundary/registry/contract audits, bounded mechanical `--fix`, governance sync | [`docs/agents/maintainer-inspector-agent.md`](./docs/agents/maintainer-inspector-agent.md) |

---

## 4. Executable Pre-Flight Command

```bash
# Single-repo pre-PR gate (checks hygiene, line endings, decoupling, env sync, registries, contracts, docs-vs-code)
python3 ../\.github/tools/eco_doctor.py check --repo . --base-ref origin/main --markdown

# Umbrella multi-repo patrol (run from ar-suture-ai root)
python3 code/.github/tools/eco_doctor.py check --umbrella . --markdown
```
