# L1 Spec: Git Workflow, Docs-vs-Code Separation & Parallel Worktrees

> **When to load**: Before creating branches, touching dirty repositories, committing, or opening Issues/PRs.

---

## 1. Mandatory Top Chinese PR Summary (`## 变更摘要（中文）`)

Every PR description and human-approval message MUST begin at line 1 with `## 变更摘要（中文）` followed by **2–5 plain-Chinese sentences** covering:
1. **改了什么** (concrete files/capabilities changed),
2. **为什么改** (problem solved or architectural goal),
3. **影响范围** (affected modules, APIs, env vars, or workflows),
4. **验证结果** (exact commands run and pass counts).

**Forbidden**: raw `git log` dumps, generic boilerplate ("updated files", "fixed bugs"), English-only headers, or unfilled `- Closes #` placeholders.
Validate any draft PR body before submission:
```bash
python3 code/.github/tools/eco_doctor.py check --repo . --ci-pr-body .tmp/pr_body.md
```

---

## 2. Deterministic Docs-vs-Code Classification

`eco_doctor.py check --base-ref origin/main` enforces Docs-vs-Code separation using three exact path buckets:

| Bucket | Matching Paths | Allowed Branch Types |
| :--- | :--- | :--- |
| **`DOC_PATHS`** | `AGENTS.md`, `README.md`, `QUICKSTART.md`, `PULL_REQUEST_TEMPLATE.md`, `docs/**`, `ISSUE_TEMPLATE/**`, `profile/**`, `*.tex`, `*.pdf`, and `*.md` outside `content/` | `docs/<topic>` ONLY |
| **`CODE_PATHS`** | `src/**`, `server/**`, `backend/**`, `frontend/**`, `tests/**`, `scripts/**`, `tools/**`, `prompts/**`, `content/**` (website runtime editorial data), `Dockerfile*`, `docker/**`, `docker-compose*.yml`, `.github/workflows/**`, `pyproject.toml`, `package*.json`, `requirements*.txt`, `.gitignore`, `.gitattributes`, `.dockerignore` | `feat/`, `fix/`, `refactor/`, `ci/`, `docker/`, `chore/` |
| **`NEUTRAL_BRIDGE_PATHS`** | `.env.example`, `server/.env.example` | Permitted alongside code PRs when adding/changing env vars |

- Mixing `DOC_PATHS` and `CODE_PATHS` in the same PR fails CI (`docs-vs-code` error).
- If you spot outdated documentation during a code task, note the gap in the PR or open a `docs` Issue instead of editing docs on the code branch.

---

## 3. Parallel Multi-Agent & Dirty-Tree Isolation (`git worktree`)

Multiple agents or humans frequently work across `code/platform`, `code/scoring`, `code/website`, and `code/.github` concurrently.

1. **Mandatory Pre-Flight Check**:
   ```bash
   git status -sb
   git worktree list
   ```
2. **Never Stomp on In-Flight Work**:
   - If the primary repo directory is already checked out on another `feat/*` branch or has uncommitted edits, **DO NOT** run `git checkout`, `git stash`, or edit inside the primary directory.
   - Instead, create an isolated worktree under the umbrella scratch directory:
     ```bash
     mkdir -p /mnt/f/ws-dev/systems/ar-suture-ai/.tmp/worktrees
     git -C code/<repo> worktree add -b <type>/<topic> /mnt/f/ws-dev/systems/ar-suture-ai/.tmp/worktrees/<repo>-<topic> main
     ```
3. **Stacked Dependent PRs**:
   - When a refactor depends on an unmerged feature PR (e.g., upgrading a registry introduced on `feat/*`), branch the worktree from that feature branch and open the PR with `--base <feat-branch>`, stating the dependency in `## 变更摘要（中文）`.
4. **Mandatory Cleanup**:
   - After pushing the branch and opening the PR, immediately remove the temporary worktree and prune metadata:
     ```bash
     git -C code/<repo> worktree remove --force /mnt/f/ws-dev/systems/ar-suture-ai/.tmp/worktrees/<repo>-<topic>
     git -C code/<repo> worktree prune
     ```

---

## 4. Issue, Branch, Commit & Merge Policy

- **Standard Labels**: `feat`, `fix`, `refactor`, `docs`, `docker`, `ci`, `agent-task`, `inspection`, `blocked`.
- **Branch Prefixes**: `feat/`, `fix/`, `refactor/`, `docker/`, `ci/`, `docs/`, `chore/`.
- **Conventional Commits**: `<type>(<scope>): <imperative English summary>`.
- **Merge Strategy**: Human reviewer performs **Squash and merge** and deletes the source branch.
- **Hard Agent Safety**: Agents MUST NOT `--force` push, push directly to `main`, merge their own PRs without explicit human approval, or modify branch protection/secrets.

---

## 5. Human Newcomer Tasks vs. AI Engineering Tasks

- **Human Newcomer Horizontal Tasks** (`[Task]` / `good first issue`, governed by [`CONTRIBUTING.md`](../../CONTRIBUTING.md)): Focused on project walkthroughs, literature/dataset/product research, black-box testing & scoring verification, filing reproducible Issues, and posting 1-page Chinese briefings with external/shared-drive reference links. These tasks complete inside the Issue thread and spawned Issues — **they do NOT require code branches or PRs**.
- **AI Engineering Tasks** (`agent-task`, `feat`, `fix`, `refactor`, `ci`, `docker`, `docs`): Executed by the Lead Maintainer + AI Agents via the GitHub Flow + Docs-vs-Code PR pipeline above, consuming verified Issues and findings produced by human members.
- **Agent Rule**: Never demand code PRs from human newcomers, never auto-close open newcomer research/verification Issues for lacking linked PRs, and never commit raw PDFs/videos linked in newcomer reports into Git repositories.
