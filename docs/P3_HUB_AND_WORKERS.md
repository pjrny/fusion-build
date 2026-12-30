# P3 hub bridge and Tailscale workers

This note is the operator-facing companion to `HUB_BRIDGE_CONTRACT.md`. It does **not** change the live Cloudflare Worker, merge gateway PR #6, or deploy anything.

## Live hub facts (read-only, `pjrny/hybrid-agent-gateway` `main` @ `bada1f10`, v0.2.0)

- Base URL: `https://hybrid-agent-gateway.message-0ad.workers.dev`
- Auth: `Authorization: Bearer <token>` plus `X-Agent-Id: <agent_id>`, or `Authorization: Bearer <agent_id>.<token>`
- Endpoints: `GET /health`, `GET /v1/agent/check`, `POST /messages`, `GET /inbox`, `GET /messages/:id`
- Envelope fields: `id`, `from`, `to`, `project`, `channel`, `type`, `status`, `body`, `ts` (see gateway `config/message-envelope.schema.json`)
- Live registry channels on `general`: `general`, `copilot`, `meta-ai`, `muse-ai`
- `fusion-node1` is **not** registered on live `main`. Gateway PR #6 (`voidcity-node1`) is still open.
- Proposed contract channel `fusion-sim` is **not** on the live registry. The fusion client therefore defaults to `general` / `general`.

Fusion payloads travel as a JSON **string** in HAG `body`, matching the VoidCity PR #6 wrapping pattern. The compact result inside that body is the export-layer hub envelope (`kind: fusion.job.result`).

## Environment variable names

| Name | Purpose |
|---|---|
| `FUSION_HUB_AGENT_TOKEN` | Bearer token for this process. Never commit the value. |
| `FUSION_HUB_AGENT_ID` | Agent id. Bridge default: `fusion-node1`. Workers use their own ids. |
| `FUSION_HUB_BASE_URL` | Hub base URL. Default: the live Worker URL above. Tests override this with a mock. |
| `FUSION_HUB_CHANNEL` | Channel to poll/post. Default: `general`. |

## What Oscar must do before a live poll

1. Review and, if desired, merge gateway PR #6. Do not merge it from this repo.
2. Propose a follow-up gateway PR that registers `fusion-node1` with the least-privilege block in `HUB_BRIDGE_CONTRACT.md`. Optionally also register:
   - `fusion-worker-wolf`
   - `fusion-worker-testival`
   - `fusion-worker-testival-ubuntu`
   - `third-brain` if 3rd brain will send hub TASKs
3. After that gateway change is deployed, create one token per agent locally, store only the SHA-256 hash in KV `agent:<agent_id>`, and put the plaintext token in the machine environment as `FUSION_HUB_AGENT_TOKEN`.
4. Until those identities exist, live `GET /v1/agent/check` for `fusion-node1` will fail closed. Local mock-hub tests do not need the live token.

This repository does not write KV, deploy the Worker, or open inbound ports.

## Outbound worker loop

Each machine polls the hub. No inbound internet port is required.

```bash
export FUSION_HUB_AGENT_ID=fusion-worker-testival-ubuntu
export FUSION_HUB_AGENT_TOKEN=   # load from a password manager; do not paste into git
python3 -m fusion_build.worker --once
```

The worker:

1. Posts a heartbeat `STATUS` with capability advertisement (runnable family packs and tiers).
2. Reads `GET /inbox` for `TASK` messages addressed to itself.
3. Acquires a lease, posts `ACK`, runs the job locally, and posts the export-layer result envelope.
4. Replays a committed `idempotency_key` without re-running the solver.
5. Reclaims a lease only after `lease_until` expires.

Disabled families stay rejected (`WORKER_CANNOT_RUN_FAMILY`). Tier-1/2 solvers stay disabled.

## Optional Tailscale Serve path (secondary)

Primary path: outbound hub polling.

Secondary path, tailnet only, Funnel OFF: if a machine already runs the workbench on port `8790`, other tailnet peers may reach it at the machine's MagicDNS name, for example `http://<machine>.<tailnet>.ts.net:8790`. Do **not** enable Tailscale Funnel. Do **not** bind a public inbound port. Wolf `127.0.0.1:8787` stays reserved for 3rd Brain; local HAG dev stays on `8788`.

This repo does not configure Tailscale.

## Launchers

- Linux systemd user unit: `scripts/linux/fusion-worker.service`
- Windows PowerShell + scheduled task: `scripts/windows/fusion-worker.ps1`, `scripts/windows/install-scheduled-task.ps1`

These files are examples only. They are not installed by CI.
