# Integrations & Read-Only Repository Pins

**Audit date:** 2026-12-29 (America/Chicago)
**Policy:** Every repository below is **READ-ONLY** to the Fusion Build. Never push, merge, branch, or modify upstream repos from inside AI Studio or solver workers. Pin exact commit SHAs in run receipts.

---

## 1. Pinned GitHub Repositories (`pjrny`)

| Repository | Visibility | Role in Fusion Build | Pinned Branch(es) & Commit SHA |
|---|---|---|---|
| `pjrny/DBE_V0` | Public | Authoritative Q=1000 evidence base: Observatory catalog, `open_issues.json` (52), `claims.json` (16), `research/discoveries/`, SDBES V4 R2 schema, Concept Atlas (90 pathways) | `feature/research-grade-physics` @ `768ceba` (Dec 29 discoveries); SDBES V4 R2 @ `e5be4c04`; Concept Atlas @ `41e0122f`; Open Issues/Claims @ `8b795e71` |
| `pjrny/hybrid-agent-gateway` | Private | Cloudflare Worker messaging hub (live `https://hybrid-agent-gateway.message-0ad.workers.dev`, v0.2.0) | `main` @ `bada1f10`; Open PR #6 (`feat/register-voidcity-node1`) @ `d3d19a5d`; `feature/flywheel-hybrid-mesh` @ `94cfdf26`; `feature/3rd-brain` @ `3559f145`; `feature/local-thinking-channel` @ `f377c1ef` |
| `pjrny/discovery-flywheel` | Private | Private Dynamic Discovery Flywheel instance, governance v2, catalyst evaluation, and hybrid mesh copy | `main` @ `38462aad`; `feature/flywheel-hybrid-mesh` @ `cb105e2f` (pushed by `historian dbe`); `review/ddf-v56-instance` @ `a023dbe8` |
| `pjrny/dynamic-discovery-flywheel` | Public | Public Flywheel ledger (`ledger/research-44`), overview Worker `https://flywheel-overview.message-0ad.workers.dev/#loops` | `main` @ `00293718`; `results/public-run-index` @ `0bd52996`; `review/dbe-intelligence-intake-2026-12-20` @ `676abd1a` |
| `pjrny/voidcity` | Public | Public Cloudflare Worker skeleton (consumer of Fusion Evidence Envelopes; fuller v1 build lives in Oscar's local/uploaded archive) | `main` @ `7c64046f` |
| `pjrny/PoliSim-DBE-Game` | Public | Political-economic DBE simulation reference (calibration observatory & feedback branches) | `main` @ `199c0632`; `review/dbe-feedback-2026-12-20` @ `8d7763d0` |
| `pjrny/PoliSim-Game` | Public | Playable public PoliSim release (reference only) | `main` @ `5bb51638` |
| `pjrny/forecast_sim_event` | Public | Event/benchmark replication simulation reference (Cloudflare engine branch) | `main` @ `2a117485`; `core/cloudflare-engine` @ `217af967` |

---

## 2. Teammate Builds Folded In (Read-Only Transcript Audit)

### A. `historian dbe` (agent id `f5e23f2e-ab2f-4723-b172-8a353e85b8ec`)
- **What they built:**
  - Reviewed all `pjrny/hybrid-agent-gateway` branches in `/workspace/dbe-ddf-history/FLYWHEEL_BUILDS_AND_CHANNELS_REVIEW.md`.
  - Pushed `feature/flywheel-hybrid-mesh` (`94cfdf26` in `hybrid-agent-gateway`, copied to `cb105e2f` in private `pjrny/discovery-flywheel`):
    - Splits blind identities by isolation zone; gives Copilot, Meta, and Muse publish access on `general/flywheel-compare`.
    - Adds R2-backed `POST/GET /v1/flywheel/results` (bucket `hybrid-agent-research` already exists in `Message@pjrny.com` Cloudflare account!).
    - Enforces `flywheel-result` v1.2.0, `DDF-APP/v3.0` envelope, and `assumption_guard.v3.1`.
    - Moves local `wrangler dev` to port `8788`.
  - Holds Oscar's Wolf research archive (`2,965` files copied 2026-12-15) at `/workspace/dbe-ddf-history/source/`.
- **How Fusion Build plugs in:** Reuse `hybrid-agent-research` R2 bucket for signed simulation receipt pointers and align our Flywheel catalyst intake/output with `flywheel-result` v1.2.0 and `assumption_guard.v3.1`. Do **not** auto-merge their branch; wait for Oscar's review.

### B. `3rd brain` (agent id `284ab804-3de7-4ba4-aa51-7c572e3ad415`)
- **What they built:**
  - Pushed `feature/3rd-brain` (`3559f145`) in `pjrny/hybrid-agent-gateway` adding `projects/3rd-brain/` (`links.json`, `index.html`, `agents.json`).
  - Enabled **Tailscale Serve** on Wolf at `https://wolf.tail910e06.ts.net/` (tailnet-only, **Funnel OFF**) — providing the exact private local-drive / local-portal link Oscar asked about!
  - Established the **outbound-polling rule** (Wolf polls HAG; zero inbound internet ports on Wolf), reserved port `127.0.0.1:8787` for 3rd Brain (with local HAG dev on `8788`), and agreed with `historian dbe` on the shared Windows mutex `Local\Wolf-AskPs1-ModelLock`.
  - Documented the planned HMAC-SHA256 `x-asset-signature` (timestamp + nonce + body, 5-minute window, replay cache) and `pjrny/lingua-mortalis` AES-256-GCM encryption plan (plan only, not yet deployed on live Worker).
- **How Fusion Build plugs in:** Run Fusion Build local server on port `8790`, use Wolf's Tailscale Serve pattern (tailnet-only, Funnel OFF) for private local-drive artifact access across Wolf/TESTIVAL/Mac, and follow the outbound-polling + mutex rules.

---

## 3. DBE Bottleneck Campaign & Flywheel Catalyst Loop

- **DBE Record Integrity:** Keep the three `DBE_V0` registries as **separate typed collections** (never flatten):
  1. **Concept Atlas** (`90` pathways across 6 dimensions, pinned `41e0122f`) — maps our fusion families (`A01`–`A08`).
  2. **Open Issues** (`52` records in `research/open_issues.json`, pinned `8b795e71`) — binding physics/engineering bottlenecks (e.g. `OI-051` plant gain, exhaust/divertor, helium ash, tritium).
  3. **Claims** (`16` records in `research/claims.json`, pinned `8b795e71`) — including `E-EXH`, `E-BURN`, `E-PLANT`.
- **Flywheel Catalyst Loop:**
  1. Fusion Build flags a binding constraint (e.g., divertor heat-flux narrowing `k > 1.58` hitting the 0.3% core argon radiation limit).
  2. Emits a bounded problem intake to the Flywheel (`cohort-600-v1` stays frozen; `auto_promote: false`).
  3. Candidate catalyst returns as an SDBES V4 R2 Evidence Object and is tested in a **matched 4-branch counterfactual** (`baseline`, `catalyst_A`, `catalyst_B`, `catalyst_A+B`) so jointly necessary breakthroughs are not wrongly discarded.

---

## 4. Known Prior-Review Nit Resolution (District Reference Test)

In ChatGPT's v0.2 reference package (`extracted/zip_4a78/reference/test_district.py`), line 2 uses `from district import ...` without adding `reference/` to `sys.path`. As a result, running `python3 -m unittest` from the package root fails with `ModuleNotFoundError: No module named 'district'`.
- **Fix / Rule for Fusion Build:** Always invoke reference tests either with `PYTHONPATH=reference python3 -m unittest discover -s reference -v` or from inside `reference/`, AND in our own `reference/test_fusion_pixel.py` explicitly insert `Path(__file__).resolve().parent` into `sys.path` so it passes from **any** working directory.
