# L1 Spec: Full-Stack Debugging & Split-Node Deployment Playbook

> **When to load**: When troubleshooting local Docker full-stack connectivity, diagnosing failed training sessions or scoring jobs, or preparing production deployment across the **Cloud** and **Compute** nodes.

---

## 1. Split-Node Production Topology

SutureAI-CN separates public web traffic from GPU/VLM scoring compute across two distinct nodes:

```text
[Public Users / HTTPS]
        │
        ▼
┌──────────────────────────────────────────────────────────┐
│ Cloud Node (Lightweight Linux Server + Caddy / Nginx)    │
│  - website  :8080 -> frontend(:80) -> backend(:8010)     │
│  - platform :8000 -> frontend(:80) -> backend(:8000)     │
└───────────────────────────┬──────────────────────────────┘
                            │ Authenticated SSH Tunnel / Private VPN
                            │ Authorization: Bearer <SCORING_API_KEY>
                            ▼
┌──────────────────────────────────────────────────────────┐
│ Compute Node (Internal / GPU / VLM Scoring Server)       │
│  - scoring  127.0.0.1:9000 (NEVER bind 0.0.0.0:9000)     │
└──────────────────────────────────────────────────────────┘
```

### Critical Docker Networking Rule (`127.0.0.1` Loopback Trap)
- Inside `platform`'s Docker container, `http://127.0.0.1:9000` points to **`platform`'s own container**, NOT the host machine!
- `platform/docker-compose.yml` configures `extra_hosts: ["host.docker.internal:host-gateway"]` on `backend`:
  - **Local Docker Desktop full-stack debugging** (all 3 services on one machine): set `SUTURE_SCORING_URL=http://host.docker.internal:9000`.
  - **Cloud Node with SSH tunnel** (`ssh -L 127.0.0.1:9000:127.0.0.1:9000 compute` or WireGuard/private IP): point `SUTURE_SCORING_URL` to the tunnel/private endpoint reachable from inside the `platform` container and set matching `SUTURE_SCORING_API_KEY` == `SCORING_API_KEY`.
  - **Local bare-metal dev (`npm start`, non-Docker)**: `SUTURE_SCORING_URL=http://127.0.0.1:9000` works directly.

---

## 2. One-Command Full-Stack Debugging (`debug`)

Run from `/mnt/f/ws-dev/systems/ar-suture-ai`:
```bash
python3 code/.github/tools/eco_doctor.py debug --umbrella . --markdown
```
What it inspects safely (read-only, all API keys masked):
1. Effective config summary for `platform`, `scoring`, and `website` (plus `SUTURE_SCORING_API_KEY` vs `SCORING_API_KEY` match status).
2. Live HTTP health probes (`/api/health`, `/api/v1/health`, `/v1/health`, `/v1/capabilities`).
3. **Read-only SQLite failure inspector**: queries the 5 latest failed records from `code/platform/data/app.db` (`training_sessions`) and `code/scoring/data/jobs.db` (`jobs`) without locking or modifying databases.

Use `--no-http` for offline config & SQLite-only inspection.

---

## 3. Pre-Deployment Validation (`deploy-check`)

Always run `deploy-check` for the target node role before starting or updating production containers:

```bash
# Cloud Node pre-flight (platform + website)
python3 code/.github/tools/eco_doctor.py deploy-check --umbrella . --role cloud --env-mode prod --markdown

# Compute Node pre-flight (scoring)
python3 code/.github/tools/eco_doctor.py deploy-check --umbrella . --role compute --env-mode prod --markdown

# Same-host dev full-stack pre-flight
python3 code/.github/tools/eco_doctor.py deploy-check --umbrella . --role all --env-mode dev --markdown
```

Blocking errors caught automatically in `prod` mode:
- `platform`: `SUTURE_SCORING_URL` using container loopback `127.0.0.1`/`localhost`, missing `host.docker.internal` mapping, or empty `SUTURE_SCORING_API_KEY` when `http` scoring is active.
- `website`: empty or placeholder `.example` `PUBLIC_PLATFORM_URL`.
- `scoring`: port `9000` bound without `127.0.0.1:`, `SCORING_ENABLE_DEBUG_UI=true`, empty `SCORING_API_KEY`, or missing `VLM_API_KEY` / `VLM_MODEL` for `vlm_events`.
- Cross-service (`--role all`): mismatch between `SUTURE_SCORING_API_KEY` and `SCORING_API_KEY`.

---

## 4. Post-Deploy Live Smoke Verification (`smoke`)

After `docker compose up -d --build` on either node, verify live endpoints immediately:
```bash
# Cloud Node smoke check
python3 code/.github/tools/eco_doctor.py smoke \
  --platform-url http://127.0.0.1:8000 \
  --website-url http://127.0.0.1:8080

# Compute Node smoke check (verify health, ffmpeg/ffprobe, and schemaVersions: [1])
python3 code/.github/tools/eco_doctor.py smoke \
  --scoring-url http://127.0.0.1:9000 \
  --scoring-api-key "$SCORING_API_KEY"
```
If any probe returns non-zero, inspect container logs (`docker compose logs --tail=50`) and roll back to the previous known-good image/commit immediately.
