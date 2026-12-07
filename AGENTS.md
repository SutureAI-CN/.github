# SutureAI-CN Organization Engineering & Agent Collaboration Standards

> **Audience**: All AI coding agents (Antigravity, Claude Code, Codex, Copilot, etc.) and human engineers working in any `SutureAI-CN` repository.
>
> **Scope**: Organization-wide mandatory baseline. Each repository's root `AGENTS.md` adds repo-specific commands, ports, and boundaries on top of this document.

---

## 1. Approval & PR Summary Rule (Mandatory Top Chinese Block)

Every Pull Request description and every agent handoff / approval submission **MUST** begin at the very top with a handwritten **Chinese** summary section (`## 变更摘要（中文）`):

- Explain in **2–5 clear, plain-Chinese sentences** written for a human reviewer:
  1. **到底改了什么** (what actually changed in concrete terms),
  2. **为什么这么改** (the problem solved or goal achieved),
  3. **影响了哪些模块/接口/配置** (scope & blast radius), and
  4. **如何验证** (exact tests/builds run and results).
- **STRICTLY FORBIDDEN** at the top of a PR or approval message:
  - Raw `git log` dumps or commit subject lists,
  - Generic boilerplate ("updated files", "fixed bugs", "refactored code"),
  - English-only summaries without the top Chinese block.
- Technical checklists, linked issues, and English implementation notes belong **below** the Chinese summary.

---

## 2. Strict Documentation-vs-Code Separation (Hard Rule)

Documentation changes easily bloat diffs, pollute agent context windows, and tangle doc edits with code rollbacks. Therefore:

- **NEVER mix documentation work with functional code changes in the same branch or PR.**
- **Pure documentation PRs** (`docs/**`, `README.md`, `QUICKSTART.md`, architecture notes, specs, guides, `.tex`, PDFs, `AGENTS.md`, templates) MUST live on their own `docs/<short-topic>` branch and be submitted as standalone PRs.
- **Code PRs** (`src/`, `server/`, `backend/`, `frontend/`, `tests/`, `Dockerfile`, `docker-compose.yml`, `.github/workflows/`) MUST touch only code, tests, and runtime/container config.
  - **Only permitted tiny exception**: updating `.env.example` for a newly added env var, or a 1–3 line CLI/endpoint reference strictly required to keep an existing command accurate. Any new doc file or multi-paragraph documentation update MUST go into a separate `docs/<short-topic>` PR.
- When an agent discovers outdated docs while working on a code task, it MUST **note the doc gap in the PR or open a follow-up `docs` Issue** rather than editing unrelated documentation in the same PR.

---

## 3. Architecture & Decoupling Principles

1. **Cross-Repository Decoupling**:
   - Services across `SutureAI-CN` (`platform`, `scoring`, `website`, and private ops/gateway repos) communicate **strictly via versioned HTTP JSON contracts** (e.g., `/v1/jobs`, `schemaVersion: 1`, `/api/v1/*`).
   - NEVER import source code across repositories and NEVER share a single SQLite database file across services.
2. **Intra-Repository Decoupling**:
   - **Frontend / Backend**: Frontend code communicates with backend code strictly through `/api/*` HTTP endpoints so clients can be split into independent repositories later with zero backend refactor.
   - **Code vs. Prompts / Content / Config**: Keep LLM/VLM prompts in `prompts/`, website articles/metadata in `content/`, and runtime secrets/endpoints in environment variables (`.env`, never committed).
   - **Extension via Registries**: Add new capabilities through established plugin/provider interfaces (`ScoringProvider`, `ScoringEngine`, `MODULE_REGISTRY`, `widgets/registry.js`) instead of adding hardcoded conditionals to core routers.
3. **Single-Goal Scope**:
   - One branch / one PR = one clear goal. Do not perform unsolicited refactors outside the task boundary.

---

## 4. Docker-First Development & Runtime Hygiene

All deployable services in `SutureAI-CN` are developed and delivered **Docker-first**:

1. **Required Container Assets** (per service repo):
   - Minimal, reproducible `Dockerfile` (multi-stage build for frontend assets; non-root runtime user; explicit `HEALTHCHECK`),
   - `.dockerignore` (exclude `.git`, `.venv`, `node_modules`, `.env`, `data/`, `uploads/`, `.tmp/`),
   - `docker-compose.yml` for one-command local & server startup (`docker compose up --build`),
   - `.env.example` documenting every required/optional environment variable.
2. **Organization Port Allocation** (prevents collisions on single-host deployments):

| Service Repo | Default Port | Exposure Policy |
| :--- | :--- | :--- |
| `platform` | `8000` (unified web + `/api` container port) | Public via reverse proxy (`app.<domain>`) |
| `website` | `8080` host (`frontend` :80 -> `backend` :8010) | Public via reverse proxy (`<domain>`) |
| `scoring` | `127.0.0.1:9000` | **Internal / localhost only** — never expose directly to public internet |
| Ops / Gateway (private) | `80` / `443` | Public TLS gateway; admin/agent channel strictly authenticated & restricted |

3. **Zero Host Leakage**:
   - NEVER hardcode local drive paths (`C:/Users/...`, `D:/...`, `F:/...`), personal server IPs, API keys, or `.pem` files in code, Dockerfiles, or Compose files.
   - Mount mutable runtime data (`data/`, `uploads/`, `content/`) as Docker volumes rather than baking them into images.
   - Keep ephemeral agent/debug artifacts strictly inside `.tmp/` (gitignored) and clean them up before committing.

---

## 5. Issue Workflow

1. **File an Issue First**: Any new feature, bug fix, refactor, Docker/CI change, or delegated agent task MUST have an Issue (trivial 1-line typo fixes exempt).
2. **Use Organization Issue Forms**:
   - `agent_task.yml` — Delegated AI agent tasks (must specify Goal, Allowed File Boundaries, Out-of-Scope, and Exact Verification Commands).
   - `feature.yml` — New feature or enhancement.
   - `bug.yml` — Reproducible defect.
3. **Standard Labels**: `feat`, `fix`, `refactor`, `docs`, `docker`, `ci`, `agent-task`, `blocked`.
4. **Traceability**: Every non-trivial PR MUST link its Issue via `Closes #<id>` or `Refs #<id>`.

---

## 6. Branching, Commits & Merge Policy

1. **GitHub Flow (`main` is always releasable)**:
   - NEVER commit or push feature/fix work directly to `main`.
   - Always branch from up-to-date `main` using a typed prefix:
     - `feat/<short-topic>`
     - `fix/<short-topic>`
     - `refactor/<short-topic>`
     - `docker/<short-topic>`
     - `ci/<short-topic>`
     - `docs/<short-topic>` *(strictly docs-only!)*
     - `chore/<short-topic>`
2. **Conventional Commits**:
   - Use concise English commit subjects: `<type>(<scope>): <imperative summary>` (e.g., `feat(scoring): add 4x4 montage phase engine`, `docs(platform): update scoring contract v1`).
3. **Merge Strategy**:
   - Default to **Squash and merge** to keep `main` history linear and clean.
   - Delete the source branch immediately after merge and clean up any local git worktrees.
4. **Hard Agent Safety Boundaries**:
   - Agents MUST NOT force-push (`--force`), push directly to `main`, merge their own PRs without explicit human approval, alter branch protection rules, or touch production secrets.

---

## 7. CI / CD Requirements

### Continuous Integration (Mandatory on Every PR & `push` to `main`)
No PR may be merged while any check is failing or skipped:
1. **Build Verification**: Frontend `npm ci && npm run build` (must succeed cleanly).
2. **Automated Offline Tests**: Backend `pytest` with external VLM/LLM/paid APIs mocked (**CI MUST NEVER incur paid API spend**).
3. **Container Validation**: `docker compose config -q` (and image build check where applicable).
4. **Hygiene Gate**: Zero tracked `.env` files, private keys (`.pem`, `.key`), local databases (`.db*`), raw videos (`.mp4`), or `.tmp/` files.

### Continuous Delivery (Controlled Release)
1. Deploy **only** from `main` (or immutable release tags `vX.Y.Z`) after all CI gates are green.
2. Every service MUST expose a lightweight health endpoint (`/api/health` or `/v1/health`).
3. Server updates MUST verify the health endpoint after container switch/restart and roll back immediately if unhealthy.
4. Deployment credentials live strictly in GitHub Environment Secrets or host-local secure storage — never inside Git repositories.
