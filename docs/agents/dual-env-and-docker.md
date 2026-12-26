# L1 Spec: WSL + Windows Dual-Environment & Docker-First Runtime

> **When to load**: Before running tests, builds, or Docker commands locally on `/mnt/f/ws-dev/systems/ar-suture-ai`, or when modifying Dockerfiles, Compose files, or `.env.example`.

---

## 1. WSL + Windows Dual-Mount Rules (Critical)

When developing under `/mnt/f/ws-dev/systems/ar-suture-ai` from WSL Linux while Windows hosts the existing `.venv/` and `node_modules/`:

1. **NEVER Overwrite Windows Dependencies from Linux**:
   - Existing `.venv/` folders contain Windows Python (`Scripts/python.exe`, `Lib/site-packages`), and `node_modules/` folders contain Windows native bindings (`@esbuild/win32-x64`).
   - **NEVER** run Linux `npm install`, `npm ci`, or Linux `pip install` inside `code/{platform,scoring,website}` — doing so corrupts the Windows dev environment.
2. **WSL-Safe Invocation Recipes**:
   - Always redirect stdin (`< /dev/null`) when invoking Windows `.exe` or `cmd.exe` from non-interactive WSL subshells so processes never hang waiting on console input.
   - Always pass `--basetemp="F:\ws-dev\systems\ar-suture-ai\.tmp\pytest-<repo>"` to Windows `pytest` to avoid `PermissionError [WinError 5]` on Windows `AppData\Local\Temp`, and clean `.tmp/pytest-*` afterward.
   - Examples (run from inside the target repo directory on `/mnt/f/...`):
     ```bash
     # Python offline pytest (Windows venv from WSL)
     ./.venv/Scripts/python.exe -m pytest --basetemp='F:\ws-dev\systems\ar-suture-ai\.tmp\pytest-scoring' < /dev/null

     # Frontend Node tests & Vite build (Windows Node/npm from WSL)
     cmd.exe /c "call npm test && call npm run build" < /dev/null

     # Docker Compose validation (Windows Docker Desktop CLI from WSL)
     cmd.exe /c "docker compose config -q" < /dev/null
     ```
3. **Testing Isolated Git Worktrees**:
   - For Python worktrees, pass `WSLENV=PYTHONPATH PYTHONPATH='F:\...\wt\<src_dir>'` to the primary repo's `.venv/Scripts/python.exe -m pytest` and assert `module.__file__` resolves inside the worktree.
   - For `website` frontend worktrees, pass `FRONTEND_NODE_MODULES='F:\...\code\website\frontend\node_modules'` for `node --test`, or create a temporary Windows directory junction (`cmd.exe /c "mklink /J node_modules ..."`) for `vite build` and remove it immediately with `cmd.exe /c "rmdir node_modules"` (NEVER `rm -rf` a junction!).
4. **Line Endings (`.gitattributes`)**:
   - Every active Git repository MUST include `.gitattributes` enforcing `* text=auto eol=lf` (with `*.bat`/`*.cmd`/`*.ps1` set to `eol=crlf`) to prevent WSL-vs-Windows CRLF diff churn.

---

## 2. Docker-First Port Allocation & Runtime Hygiene

| Service Repo | Default Port | Exposure Policy | Health Endpoint |
| :--- | :--- | :--- | :--- |
| `platform` | `8000` (Nginx SPA -> `backend:8000`) | Public via reverse proxy (`app.<domain>`) | `GET /api/health` |
| `website` | `8080` host (`frontend` :80 -> `backend` :8010) | Public via reverse proxy (`<domain>`) | `GET /api/v1/health` |
| `scoring` | `127.0.0.1:9000` | **Internal localhost ONLY** — never bind `0.0.0.0:9000` | `GET /v1/health` |

- Every service repo MUST maintain: multi-stage/minimal non-root `Dockerfile` with `HEALTHCHECK`, `.dockerignore`, `docker-compose.yml`, and `.env.example` kept in sync with `config.py`.
- Mount mutable data (`data/`, `uploads/`) and read-only assets (`prompts/`, `content/`) as volumes rather than baking them into images.
- Zero hardcoded drive paths (`C:\Users\`, `F:\ws-dev`, `/mnt/f/`), private IPs, or secrets in tracked runtime files.
