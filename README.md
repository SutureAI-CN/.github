# SutureAI-CN Organization Profile, Governance & Ecosystem Tooling

This repository is the single source of truth for **`SutureAI-CN`** engineering governance, layered AI Agent specifications, cross-repo contracts, daily debug/deploy/runner utilities, and reusable CI gates:

- [`CONTRIBUTING.md`](./CONTRIBUTING.md) — Public Chinese newcomer onboarding & horizontal task-claiming guide (project walkthroughs, research, verification, Issue reporting & 1-page briefings)
- [`profile/README.md`](./profile/README.md) — Public GitHub Organization homepage
- [`AGENTS.md`](./AGENTS.md) — **L0** Organization Agent Constitution, Fast-Start protocol, & on-demand routing index
- [`docs/agents/`](./docs/agents/) — **L1** On-demand specialized specifications:
  - [`git-and-pr-workflow.md`](./docs/agents/git-and-pr-workflow.md) — GitHub Flow, Chinese PR summary, Docs-vs-Code rules, and `git worktree` isolation
  - [`architecture-and-registries.md`](./docs/agents/architecture-and-registries.md) — Decoupling boundaries, Unified Registry Standard, and contract evolution SOP
  - [`dual-env-and-docker.md`](./docs/agents/dual-env-and-docker.md) — WSL + Windows dual-environment recipes, `.gitattributes`, and Docker-first port map
  - [`debug-and-deployment.md`](./docs/agents/debug-and-deployment.md) — Split-node (`cloud` + `compute`) deployment topology, Docker networking, SQLite failure debugging, pre-deploy checks & smoke probes
  - [`maintainer-inspector-agent.md`](./docs/agents/maintainer-inspector-agent.md) — Dedicated on-demand **`eco-maintainer`** (Maintainer & Inspector Agent) role specification
- [`PULL_REQUEST_TEMPLATE.md`](./PULL_REQUEST_TEMPLATE.md) & [`ISSUE_TEMPLATE/`](./ISSUE_TEMPLATE/) — Shared PR template & Issue forms (`agent_task.yml`, `feature.yml`, `bug.yml`, `inspection_report.yml`)
- `contracts/scoring-result.v1.golden.json` — Canonical machine-readable cross-repo `ScoringResult` v1 contract baseline
- `tools/eco_doctor.py` & `.github/workflows/reusable-eco-gate.yml` — Unified stdlib Python CLI (`snapshot`, `sync`, `run`, `debug`, `deploy-check`, `smoke`, `doc-drift`, `check`, `fix`) and reusable GitHub Actions governance gate
