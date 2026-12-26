# SutureAI-CN Organization Profile, Governance & Ecosystem Tooling

This repository is the single source of truth for **`SutureAI-CN`** engineering governance, layered AI Agent specifications, cross-repo contracts, and reusable CI/inspection tooling:

- [`profile/README.md`](./profile/README.md) — Public GitHub Organization homepage
- [`AGENTS.md`](./AGENTS.md) — **L0** Organization Agent Constitution & on-demand routing index
- [`docs/agents/`](./docs/agents/) — **L1** On-demand specialized specifications:
  - [`git-and-pr-workflow.md`](./docs/agents/git-and-pr-workflow.md) — GitHub Flow, Chinese PR summary, Docs-vs-Code rules, and `git worktree` isolation
  - [`architecture-and-registries.md`](./docs/agents/architecture-and-registries.md) — Decoupling boundaries, Unified Registry Standard, and contract evolution SOP
  - [`dual-env-and-docker.md`](./docs/agents/dual-env-and-docker.md) — WSL + Windows dual-environment recipes, `.gitattributes`, and Docker-first port map
  - [`maintainer-inspector-agent.md`](./docs/agents/maintainer-inspector-agent.md) — Dedicated **`eco-maintainer`** (Maintainer & Inspector Agent) role specification
- [`PULL_REQUEST_TEMPLATE.md`](./PULL_REQUEST_TEMPLATE.md) & [`ISSUE_TEMPLATE/`](./ISSUE_TEMPLATE/) — Shared PR template & Issue forms (`agent_task.yml`, `feature.yml`, `bug.yml`, `inspection_report.yml`)
- `contracts/scoring-result.v1.golden.json` — Canonical machine-readable cross-repo `ScoringResult` v1 contract baseline *(landed via `ci/ecosystem-doctor-and-workflows`)*
- `tools/eco_doctor.py` & `.github/workflows/reusable-eco-gate.yml` — Unified stdlib Python inspection/auto-fix CLI and reusable GitHub Actions governance gate *(landed via `ci/ecosystem-doctor-and-workflows`)*
