# Hybrid Agent Gateway Bridge & Tailscale Worker Contract

## 1. Plain-Language Summary

We do **not** build a second messaging system. Oscar already has a Cloudflare Worker messaging hub (`pjrny/hybrid-agent-gateway`, live at `https://hybrid-agent-gateway.message-0ad.workers.dev`, v0.2.0) and an open PR #6 that adds a clean, locked-down bridge identity for VoidCity (`voidcity-node1`).

This contract plugs the Fusion Build into that **exact same hub** with its own locked-down identity (`fusion-node1`). The hub carries only **lightweight job requests, acknowledgements, status updates, and pointers to signed receipts** — never raw datasets, never secrets, and never blind-project data. When Oscar's own computers (TESTIVAL PC, Wolf laptop, Mac) join over **Tailscale**, they **poll outbound** to the hub (no open inbound internet ports on his machines) and respect the existing Wolf port and model-lock rules agreed by `3rd brain` and `historian dbe`.

---

## 2. Current Live State of `pjrny/hybrid-agent-gateway` (Read-Only Audit, 2026-12-29)

- **Repository:** `pjrny/hybrid-agent-gateway` (private)
- **Live Cloudflare Worker:** `https://hybrid-agent-gateway.message-0ad.workers.dev` (D1: `hybrid-agent-messages`; R2: `hybrid-agent-research`)
- **`main` commit:** `bada1f10` (v0.2.0 messaging core)
- **Open PR #6 (`feat/register-voidcity-node1` → `main`, commit `d3d19a5d`):** Registers `voidcity-node1` with least-privilege scope: `allowed_projects: ["general"]`, `allowed_channels: ["general"]`, `permissions: ["messages:read", "messages:send"]`, `approvals: []`, per-agent SHA-256 hashed token in KV `AGENT_KEYS` (`agent:voidcity-node1`). **Still OPEN, not merged.**
- **Teammate branches (not yet merged to `main`):**
  - `feature/flywheel-hybrid-mesh` (`94cfdf26`, by `historian dbe`): adds R2-backed `POST/GET /v1/flywheel/results`, `general/flywheel-compare`, `DDF-APP/v3.0` envelope, `assumption_guard.v3.1`, local dev port `8788`.
  - `feature/local-thinking-channel` (`f377c1ef`): `src/portal.ts`, `tools/wolf-local-portal.ps1`, presence routes.
  - `feature/3rd-brain` (`3559f145`, by `3rd brain`): `projects/3rd-brain/` portal, outbound polling from Wolf, port `8787` reserved for 3rd Brain.

---

## 3. Proposed `fusion-node1` Identity (Follows PR #6 Pattern Exactly)

> **Operator gate:** Do NOT edit `pjrny/hybrid-agent-gateway` or merge PR #6 without Oscar's explicit approval. This is the exact registry entry to propose in a future PR once PR #6 is reviewed.

```json
{
  "fusion-node1": {
    "enabled": true,
    "display_name": "Fusion Build Node 1",
    "role": "Scientific Simulation Bridge",
    "scope": "general",
    "allowed_projects": ["general"],
    "allowed_channels": ["general", "fusion-sim"],
    "permissions": ["messages:read", "messages:send"],
    "approvals": [],
    "credential_name": "agent:fusion-node1"
  }
}
```

- **Authentication:** Per-agent bearer token `Authorization: Bearer fusion-node1.<token>` (or `X-Agent-Id: fusion-node1`), verified by constant-time SHA-256 comparison against KV `AGENT_KEYS["agent:fusion-node1"].token_sha256`. No shared `X-API-Key` or unbound global key.
- **No blind access:** `fusion-node1` has zero access to `projects/ddf-flywheel` or any channel carrying `blind_markers` (`ddf-flywheel`, `blind_test`, `blind-test`, `vault`, `projects/ddf-flywheel`).

---

## 4. Authorized Message Envelopes (Request / ACK / Result)

All envelopes conform to HAG's `config/message-envelope.schema.json` and carry **metadata and artifact references only**:

```json
{
  "message_id": "msg-fusion-20261229T184000Z-a1b2c3",
  "idempotency_key": "req-tok675-tier0-001",
  "correlation_id": "job-tok675-001",
  "kind": "fusion.job.request",
  "project": "general",
  "channel": "general",
  "from_agent": "fusion-node1",
  "to_agent": "tailscale-worker-testival",
  "timestamp_utc": "2026-12-29T18:40:00Z",
  "ttl_seconds": 3600,
  "payload": {
    "solver_pack": "tier0_exact_kernel",
    "fusion_family": "A01_tokamak",
    "input_manifest_sha256": "<sha256>",
    "input_uri": "r2://hybrid-agent-research/fusion/manifests/req-tok675-tier0-001.json",
    "budget_ceiling": { "max_cpu_seconds": 60, "max_usd": 0.0 }
  }
}
```

### Message Lifecycle & Deduplication / Replay Rules
1. **Request (`fusion.job.request`):** Sender generates UUID `message_id` and deterministic `idempotency_key`. HAG rejects duplicate `idempotency_key` within the dedupe window (HTTP 409 or idempotent replay of prior ACK).
2. **Acknowledgement (`fusion.job.ack`):** Worker posts ACK referencing `correlation_id` and `request_message_id` before starting compute.
3. **Result (`fusion.job.result`):** Worker uploads full output/receipt to Cloud Storage or R2 (`hybrid-agent-research`) and posts only the compact receipt pointer (`receipt_uri`, `receipt_sha256`, `status: COMMITTED | NONCONVERGED | REJECTED`, headline `Q_sci / Q_eng / Q_wall`).
4. **Replay & Freshness Guard:** Reject any message whose `timestamp_utc` is older than `ttl_seconds` (default 300 s for interactive, 3600 s for batch) or whose nonce/idempotency key was already committed. Compatible with `3rd brain`'s planned HMAC-SHA256 `x-asset-signature` (timestamp + nonce + body, 5-minute window) if end-to-end payload signing is added later.

---

## 5. Tailscale Worker Channel (TESTIVAL PC, Wolf Laptop, Mac)

- **Current status:** Tailscale MCP connector is `needsAuth` (Oscar needs to sign in). However, `3rd brain` already enabled **Tailscale Serve** on Wolf at `https://wolf.tail910e06.ts.net/` (**tailnet-only, Funnel OFF**).
- **Topology (Zero Inbound Internet Exposure):**
  1. Each local machine runs a lightweight **outbound-polling worker daemon** (`fusion-worker-poll`) that authenticates to `hybrid-agent-gateway.message-0ad.workers.dev` using its own least-privilege KV identity (`fusion-worker-testival`, `fusion-worker-wolf`, `fusion-worker-mac`).
  2. When machines need direct peer-to-peer artifact transfer (e.g., Wolf dispatching a heavy TORAX or OpenMC container job to TESTIVAL's 8-core / 32 GB RAM box, or Mac pulling a dataset cache), they communicate **strictly over the private Tailscale tailnet** (MagicDNS / WireGuard, Funnel OFF).
  3. **Coexistence rules (from `3rd brain` & `historian dbe`):**
     - Wolf port `127.0.0.1:8787` stays reserved for **3rd Brain**.
     - Local HAG `wrangler dev` stays on port `8788`.
     - Fusion Build local workbench/API uses port `8790`.
     - Any Wolf task touching local LLM/thinking runners must acquire the shared mutex `Local\Wolf-AskPs1-ModelLock`.
  4. **Machine hardware roles:**
     - **TESTIVAL PC** (Lenovo i7-9700 8-core, 32 GB RAM, Intel UHD 630, no NVIDIA): Primary local CPU solver runner (Tier-0, PROCESS, FreeGS, DESC/VMEX, FESTIM, small OpenMC/TORAX CPU runs).
     - **Wolf laptop** (HP ENVY): Control console, 3rd Brain portal, lightweight Tier-0 checks.
     - **Mac** (added Dec 29, 2026): Secondary local workbench / ARM64 container runner.

---

## 6. Security Redlines — What NEVER Travels Over the Hub

1. **No raw private or sealed research** (never mirror blind `projects/ddf-flywheel` content or raw third-party licensed PDFs/codes).
2. **No credential values, tokens, API keys, or private keys** (env var NAMES only).
3. **No bulk scientific datasets or simulation binaries** (pass `sha256` + R2/GCS/HF URI references only).
4. **No privileged or auto-approval instructions** (`approvals: []`; no blind-channel access; no automatic cloud provisioning or git push commands).

### Required Permission-Denial Acceptance Tests (Phase P3)
- `T-DENY-01`: `fusion-node1` attempting `POST /messages` to `project: "ddf-flywheel"` → must return `403 Forbidden`.
- `T-DENY-02`: `fusion-node1` sending payload containing `"blind_test"` or `"vault"` → must be rejected by blind-channel guard.
- `T-DENY-03`: Missing or wrong bearer token → `401 Unauthorized` (constant-time hash check).
- `T-DENY-04`: Replayed `idempotency_key` → deduplicated / rejected without re-running solver.

---

## 7. P3 implementation notes (fusion-build only)

The fusion-side client, mock hub, control surface, and outbound workers live in this repository. They do **not** modify `pjrny/hybrid-agent-gateway`.

- Live HAG envelopes use `id/from/to/project/channel/type/status/body/ts`. Fusion request and result documents are JSON strings in `body`. The result body is the export-layer hub envelope.
- Default live project/channel is `general` / `general`, because `fusion-sim` is not on the live registry.
- Auth token env var: `FUSION_HUB_AGENT_TOKEN`. Agent id env var: `FUSION_HUB_AGENT_ID` (default `fusion-node1`).
- Tests use `fusion_build.mock_hub` and make no live network calls.
- Operator registration steps are in `docs/P3_HUB_AND_WORKERS.md`.
