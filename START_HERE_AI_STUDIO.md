# Fusion Build — Google AI Studio Implementation Package (v0.1)

**Prepared for:** Oscar Voigt (`pjrny`, Houston, America/Chicago)
**Date:** 2026-12-29
**Scope:** Standalone, modular **Nuclear Fusion Simulation Build** using the VoidCity *pixel-as-hypergraph* paradigm, latched onto the existing Cloudflare **Hybrid Agent Gateway** (`pjrny/hybrid-agent-gateway`), pluggable into **DBE_V0** (`feature/research-grade-physics`), the **Dynamic Discovery Flywheel** (public + private repos), and **VoidCity** (via signed evidence envelopes).
**Long-term dataset goal:** Structured, provenance-tracked cross-concept fusion benchmark dataset suitable for a future NSF-style fusion data grant (program name not yet specified; do not invent a program name).

---

## Plain-Language Overview

This package lets you hand Google AI Studio a clean, phased blueprint to build the **Fusion Simulation Workbench** as its own separate repository and runtime — without rewriting VoidCity, without duplicating the Cloudflare Hybrid Agent Gateway, and without pretending unvalidated simulators work.

- **One "pixel" = one composite fusion node** (a whole reactor at one operating point, or one subsystem such as Core Plasma, Exhaust/Divertor, Magnets, Blanket/Tritium, or Plant Recirculation) carrying a typed tensor of variables and exact equations. Parent pixels aggregate child pixels **without double counting**.
- **AI Studio is the workbench and API shell**, not the physics supercomputer. Tier-0 exact algebra runs anywhere (Node/Python/Cloud Run); heavier physics solvers (TORAX, PROCESS, FreeGS, DESC, VMEX, OpenMC, TMAP8, FESTIM, ASCOT5, Hermes-3, SOLPS-ITER) run in isolated containers (Cloud Run Jobs, local Tailscale workers like TESTIVAL/Wolf/Mac, or offline artifact imports) and remain **disabled until their validation gate passes**.
- **Standing DBE physics numbers are hard acceptance tests** (reproduced in exact rational arithmetic by `reference/fusion_pixel.py`):
  - `Q_sci = 1000` is ignition minus `0.5%` (`f_alpha = 200/201 ≈ 99.5025%`).
  - `1%` confinement drop collapses `Q_sci = 1000` to `330`; `0.5%` fast-alpha loss halves `Q_sci` to `500`.
  - `Q_eng` at `675 MW, Q_sci = 1000` is `1.92–6.36` (`1.9–6.4` rounded) and `Q_wall` is `4.2–13.2`.
  - `Q_eng = 1000` requires `f_pump < 0.05%` (`< 0.046%` at `eta_th = 0.46`) and `Q_sci >= 4,262` at exact derived `ARC_M = 2822/2100` (`>= 4,272` at rounded paper `M = 1.34`).
  - Exhaust-limited tokamak size is `R ≈ 5.4–6.7 m` (conditional Park et al. sensitivity: `8.55–10.65 m` at `2x` narrower stripe; argon core limit reached at `k ≈ 1.58`).
  - A fleet of fusion nodes cannot beat its best node (exact mediant bound).
  - **AI/AGI is never counted as an energy gain**; it only improves physical parameters that must still pass conservation laws.

---

## Package Contents

| File | Purpose |
|---|---|
| `START_HERE_AI_STUDIO.md` | This master handoff prompt + phased AI Studio prompts `P0`–`P7` |
| `ARCHITECTURE.md` | Pixel-hypergraph math, composite reactor pixels, Tiers 0–3, IMAS/OMAS schema, SDBES V4 R2 crosswalk, VoidCity evidence envelope |
| `HUB_BRIDGE_CONTRACT.md` | Hybrid Agent Gateway integration (PR #6 pattern, `fusion-node1`), envelopes, dedupe/replay, Tailscale worker channel, security redlines |
| `INTEGRATIONS.md` | Read-only pinned commits for `DBE_V0`, public/private Flywheel, VoidCity, PoliSim, and teammate builds (`historian dbe`, `3rd brain`) |
| `HOSTING_AND_STORAGE.md` | Google Cloud service matrix + verified audit of all 11 connected plugins/connectors (Cloudflare, GoDaddy, Supabase, Vercel, HF, Tailscale, etc.) |
| `ENGINE_QA.md` | Plain-language + rigorous answers on engines vs digital twins, headless coordinators, 14-domain simulator research plan, and 26-channel pixel tensors |
| `MODULE_REGISTRY.json` | 10 fusion family packs + 146 vetted tools/datasets + DBE milestone campaign + Flywheel catalyst loop (all gated) |
| `reference/fusion_pixel.py` | Tier-0 exact rational arithmetic kernel (Python `fractions.Fraction`) |
| `reference/test_fusion_pixel.py` | 13 unit tests (including exact `4,262` / `4,272` reconciliation) |
| `TEST_RECEIPTS/` | Live test run output, deterministic receipt JSON, and known-nit resolutions |
| `SHA256SUMS.txt` | Cryptographic manifest of every file in this package |

---

## Copy-Paste Master Prompt for Google AI Studio

```text
You are building the standalone **DBE Fusion Simulation Build** ("fusion-build"), a modular scientific fusion simulation workbench and API that implements the VoidCity pixel-as-hypergraph architecture for nuclear fusion research.

HARD CONSTRAINTS (NEVER VIOLATE):
1. Do NOT modify or push to any upstream repository (DBE_V0, voidcity, hybrid-agent-gateway, discovery-flywheel, dynamic-discovery-flywheel). Treat all pinned references in INTEGRATIONS.md as read-only inputs.
2. Do NOT provision paid cloud resources, deploy live workers, create databases, or emit real secrets/keys. Use environment variable NAMES only. Every paid or external action stops at an explicit operator approval gate.
3. Preserve exact scientific semantics:
   - Never mix Q_sci, Q_eng, and Q_wall; always report all three together with units and provenance.
   - Missing or unmodeled quantities are ALWAYS `null` ("unknown"), NEVER `0`.
   - Every quantity in a run has EXACTLY ONE authoritative writer model (single-writer rule). Conflicting writes reject atomically with full rollback.
   - AI/AGI is NEVER credited as an energy gain; any attempt to inject `ai_energy_gain_credit` must be rejected.
   - SDBES V4 R2 rule: "Preserve information first. Aggregate second. Simulate last." Simulation outputs return as Evidence Objects requiring assessment; they never auto-promote a claim or mark a DBE bottleneck solved.
4. Keep ALL 10 fusion families (tokamak, spherical tokamak, stellarator, compact HTS/SMR, mirror, FRC, Z-pinch/DPF, MTF, laser/ICF, fusor/IEC) registered in MODULE_REGISTRY.json as separate packs with honest maturity and `enabled: false` until their validation gate passes.
5. Do NOT duplicate the Cloudflare Hybrid Agent Gateway. Integrate with `pjrny/hybrid-agent-gateway` via HUB_BRIDGE_CONTRACT.md using a dedicated least-privilege `fusion-node1` identity modeled on PR #6 (`voidcity-node1`).
6. Follow the phased build order P0 -> P7 below. Complete and pass ALL acceptance tests and receipt checks for the current phase before starting the next phase. Stop before any live cloud deployment.

REFERENCE FILES PROVIDED IN THIS PACKAGE:
- ARCHITECTURE.md (data model, composite pixels, Tiers 0-3, IMAS/OMAS names, SDBES V4 R2 crosswalk)
- HUB_BRIDGE_CONTRACT.md (Cloudflare HAG envelopes, dedupe/replay, Tailscale worker channel)
- INTEGRATIONS.md (pinned read-only commits and teammate interfaces)
- HOSTING_AND_STORAGE.md (Google Cloud + secondary free-tier hosting options)
- MODULE_REGISTRY.json (10 fusion families, 146 solvers/datasets, DBE milestone & Flywheel modules)
- reference/fusion_pixel.py and reference/test_fusion_pixel.py (exact Tier-0 oracle)

Start with Phase P0 only. Return the file tree, exact test receipts, and any operator blockers before proceeding to P1.
```

---

## Phased Build Prompts (P0 – P7)

### Phase P0 — Repository Scaffold, Tier-0 Exact Oracle & Deterministic Replay
- **Goal:** Create the clean standalone repository scaffold (Node.js 22 / TypeScript workbench + Python 3.11+ Tier-0 physics kernel), port or wrap `reference/fusion_pixel.py`, enforce single-writer + null-not-zero + atomic rollback + deterministic SHA-256 receipts, and verify byte-identical replay.
- **Files to create:** `package.json`, `tsconfig.json`, `pyproject.toml`, `src/schema/fusion-pixel.schema.json`, `src/schema/sdbes-v4-r2-crosswalk.json`, `src/kernel/tier0_bridge.ts`, `python/fusion_pixel.py`, `python/test_fusion_pixel.py`, `tests/replay.test.ts`.
- **Acceptance tests:**
  1. All 13 Python Tier-0 tests pass (reproducing `f_alpha = 200/201`, `Q_sci = 330` at 1% confinement drop, `Q_sci = 500` at 0.5% alpha loss, `Q_eng ∈ [1.92, 6.36]`, `Q_wall ∈ [4.2, 13.2]`, `Q_sci_min >= 4262` exact `ARC_M` and `>= 4272` at `M = 1.34`, mediant fleet bound, null-not-zero, single-writer conflict rejection, AI-credit rejection, deterministic replay).
  2. TypeScript wrapper invokes Tier-0 kernel and reproduces identical `receipt_sha256` across two consecutive runs.
- **Kill criterion:** Any floating-point drift on exact rational bounds, any silent `null -> 0` coercion, or any state mutation surviving a rejected writer update fails P0.
- **Stop-before-deploy:** Local tests only; no cloud deployment, no git push.
- **Copy-paste prompt (P0):**
  > Execute Phase P0 of `START_HERE_AI_STUDIO.md`. Scaffold the standalone `fusion-build` repo with TypeScript (Node 22) + Python Tier-0 kernel from `reference/fusion_pixel.py`. Implement the JSON Schema for composite fusion pixels (IMAS/OMAS field names + SDBES V4 R2 crosswalk), deterministic SHA-256 receipts, atomic rollback on writer conflict, and AI-energy-credit rejection. Run all Python and TypeScript tests and output `TEST_RECEIPTS/p0-receipt.json`. Stop before P1 or any deployment.

### Phase P1 — Composite Reactor Pixels & Multi-Family Registry (10 Packs, All Gated)
- **Goal:** Implement parent-child composite pixel expansion (1 Reactor Parent Pixel → 6 Child Subsystem Pixels: Core Plasma, Edge/Divertor, Magnets, Blanket/Neutronics, Tritium Cycle, Plant Recirculation) with strict conservation / zero double-counting aggregation, and load `MODULE_REGISTRY.json` with all 10 fusion families and 146 tools/datasets.
- **Files to create:** `src/hypergraph/composite-pixel.ts`, `src/hypergraph/conservation.ts`, `src/registry/loader.ts`, `data/MODULE_REGISTRY.json`, `tests/composite-conservation.test.ts`.
- **Acceptance tests:**
  1. Parent thermal power `P_th`, electric output `P_net`, and recirculating power `P_recirc` match child sums to exact rational precision with zero double counting.
  2. Attempting to activate any disabled family pack (e.g. FRC, Z-pinch, MTF, Laser ICF) without a passing validation receipt returns `REJECTED_UNVALIDATED_PACK`.
  3. All 146 registry entries load cleanly with valid `runtime_status`, `license`, and `access_class`.
- **Kill criterion:** Double-counted child power/inventory, or an unvalidated solver pack executing without an explicit validation receipt.
- **Stop-before-deploy:** Local only; no external downloads or installations.
- **Copy-paste prompt (P1):**
  > Execute Phase P1. Implement composite reactor pixel expansion (parent + 6 subsystem children) with exact conservation checks and zero double counting, plus the `MODULE_REGISTRY.json` loader enforcing `enabled: false` validation gates across all 10 fusion families and 146 entries. Return `TEST_RECEIPTS/p1-receipt.json` and stop.

### Phase P2 — AI Studio Workbench UI & Local API Server (Headless-First)
- **Goal:** Build the AI Studio Build-mode Node.js API + React research dashboard to inspect composite pixels, run Tier-0 sweeps, compare `Q_sci / Q_eng / Q_wall` envelopes, inspect the 6 metric groups (Scientific, Forecast, Causal, Economic, Infrastructure, Computational), and export JSON/CSV receipts. Headless CLI must produce identical receipts without the UI.
- **Files to create:** `server/index.ts`, `server/routes/runs.ts`, `server/routes/registry.ts`, `web/src/App.tsx`, `web/src/components/PixelInspector.tsx`, `web/src/components/GainEnvelopeChart.tsx`, `tests/api-headless-parity.test.ts`.
- **Acceptance tests:**
  1. API run and headless CLI run produce byte-identical `receipt_sha256`.
  2. Dashboard displays `null` values explicitly as `UNKNOWN (unmodeled)`, never `0`.
  3. All 6 metric groups render separately with units and evidence tiers (`PROVED / CONDITIONAL / OPEN / SEMANTICALLY UNVERIFIED`); no composite score hides a conservation failure.
- **Kill criterion:** UI altering simulation trajectory, displaying `0` for `null`, or conflating `Q_sci` and `Q_eng`.
- **Stop-before-deploy:** Local dev server only (default port `8790` — avoiding Wolf's `8787` 3rd Brain and `8788` local gateway dev).
- **Copy-paste prompt (P2):**
  > Execute Phase P2. Build the headless-first Node.js API (port 8790) and AI Studio React workbench for inspecting composite fusion pixels, running Tier-0 sweeps, and displaying the 6 independent metric groups and SDBES evidence labels. Verify byte-identical parity between CLI and API runs and return `TEST_RECEIPTS/p2-receipt.json`. Stop before deploying.

### Phase P3 — Hybrid Agent Gateway Bridge & Tailscale Worker Channel
- **Goal:** Implement the `fusion-node1` bridge client speaking the exact `pjrny/hybrid-agent-gateway` envelope protocol (modeled on PR #6 `voidcity-node1`), with request/ACK/result IDs, deduplication, replay protection, permission-denial tests, and an outbound-polling Tailscale worker agent spec for Oscar's TESTIVAL PC, Wolf laptop, and Mac.
- **Files to create:** `src/hub/client.ts`, `src/hub/envelope.ts`, `src/hub/tailscale-worker-contract.ts`, `tests/hub-bridge.test.ts`, `tests/hub-permission-denial.test.ts`.
- **Acceptance tests:**
  1. Duplicate `message_id` / `idempotency_key` is rejected or deduplicated idempotently.
  2. Any envelope containing blind markers (`ddf-flywheel`, `blind_test`, `vault`) or credential patterns is rejected client-side and verified against HAG blind-guard rules.
  3. Mock HAG server tests pass auth, ACK, result correlation, and permission-denial (403 on unauthorized channel/project).
- **Kill criterion:** Any raw private research, credential value, or blind-channel payload accepted into a general envelope; or any inbound internet port required on Wolf/TESTIVAL/Mac.
- **Stop-before-deploy:** Mock/local HAG tests only; do NOT call live `hybrid-agent-gateway.message-0ad.workers.dev` or merge PR #6 without Oscar's explicit approval.
- **Copy-paste prompt (P3):**
  > Execute Phase P3 following `HUB_BRIDGE_CONTRACT.md`. Implement the `fusion-node1` HAG client, signed metadata-only envelope schema, dedupe/replay protection, permission-denial tests, and outbound-polling Tailscale worker contract (respecting Wolf port 8787/8788 and `Local\Wolf-AskPs1-ModelLock`). Run all tests against a local mock HAG server and return `TEST_RECEIPTS/p3-receipt.json`. Stop before touching live Cloudflare Workers.

### Phase P4 — Tier-1/2 Open Physics Solver Adapters (Containerized, Opt-In)
- **Goal:** Define the typed adapter contract (FMI/SSP-compatible + HELICS federate wrapper) and build isolated container specs + dry-run fixture adapters for the first Tier-1/2 open-source stack: **TORAX** (core transport), **PROCESS** (plant systems), **FreeGS** (tokamak equilibrium), **DESC / VMEX** (stellarator equilibrium), **OpenMC + Paramak** (neutronics), **FESTIM / TMAP8** (tritium), **ASCOT5** (fast alphas), and **Hermes-3** (edge/divertor). Keep licensed/restricted codes (SOLPS-ITER/EIRENE, TRANSP, GENE, MCNP, Serpent, JINTRAC) strictly as `external_licensed_or_restricted` metadata stubs.
- **Files to create:** `src/adapters/adapter-contract.ts`, `src/adapters/helics-federate.ts`, `adapters/torax/`, `adapters/process/`, `adapters/freegs/`, `adapters/desc/`, `adapters/openmc/`, `adapters/festim/`, `adapters/hermes3/`, `tests/adapter-contract.test.ts`.
- **Acceptance tests:**
  1. Every adapter declares exact IMAS/OMAS input/output paths, units, single-writer claims, validity bounds, and nonconvergence behavior (explicit `NONCONVERGED` status, never placeholder numbers).
  2. Dry-run fixture tests pass for all 7 open adapters; licensed stubs fail closed with `UNAVAILABLE_REQUIRES_LICENSE`.
- **Kill criterion:** Any adapter returning synthetic fallback numbers on nonconvergence, or attempting to download/run a licensed code.
- **Stop-before-deploy:** Do NOT build or push Docker images to Artifact Registry or launch Cloud Run Jobs yet.
- **Copy-paste prompt (P4):**
  > Execute Phase P4. Implement the typed solver adapter contract (HELICS + IMAS/OMAS mapping + SDBES V4 R2 metadata) and container/fixture definitions for TORAX, PROCESS, FreeGS, DESC/VMEX, OpenMC+Paramak, FESTIM/TMAP8, ASCOT5, and Hermes-3, with fail-closed stubs for licensed codes. Verify nonconvergence rejection and return `TEST_RECEIPTS/p4-receipt.json`. Stop before building/pushing cloud containers.

### Phase P5 — Experimental Benchmark Dataset Ingestion & Validation Layer
- **Goal:** Build read-only ingestion + schema validation pipelines for the open experimental and equilibrium benchmark datasets: **FAIR-MAST**, **TokaMark** (noting shared MAST ancestry with FAIR-MAST), **Fusion Equilibrium Challenge** (9,121 DIII-D + MAST shots), **TCV-X21** (edge/divertor), **VEQDB**, and **OpenSTEP** (explicitly flagged as simulation-derived, not experimental).
- **Files to create:** `src/datasets/manifest.ts`, `src/datasets/imas-mapper.ts`, `src/datasets/provenance-check.ts`, `tests/dataset-provenance.test.ts`.
- **Acceptance tests:**
  1. Dataset manifests enforce ancestry tags (FAIR-MAST/TokaMark overlap flagged; OpenSTEP tagged `simulation_derived`).
  2. Every benchmark record carries license, citation DOI/URL, device family, and SHA-256 content hash.
- **Kill criterion:** Mixing simulation-derived data with experimental shot data without an explicit provenance flag, or dropping license attribution.
- **Stop-before-deploy:** Schema + small fixture tests only; do NOT bulk-download multi-GB datasets without operator confirmation.
- **Copy-paste prompt (P5):**
  > Execute Phase P5. Build the dataset manifest, IMAS/OMAS mapper, and provenance/ancestry validator for FAIR-MAST, TokaMark, Fusion Equilibrium Challenge, TCV-X21, VEQDB, and OpenSTEP. Enforce experimental-vs-simulation tagging and license checks. Return `TEST_RECEIPTS/p5-receipt.json` and stop.

### Phase P6 — DBE Bottleneck Milestone Campaign & Flywheel Catalyst Loop
- **Goal:** Wire the read-only **DBE Milestone Dependency Graph** (90 Atlas pathways, 52 open issues, 16 claims — kept as distinct record types, never flattened) and the **Discovery Flywheel Catalyst Bridge** (matched no-breakthrough counterfactual branch, frozen `cohort-600-v1`, `auto_promote: false`, plus the 4-branch joint-constraint catalyst test where relaxing power OR materials alone gives 0 gain while relaxing both unlocks production).
- **Files to create:** `src/campaign/milestone-graph.ts`, `src/campaign/flywheel-bridge.ts`, `tests/catalyst-4branch.test.ts`, `tests/milestone-counterfactual.test.ts`.
- **Acceptance tests:**
  1. All 4 branches of the joint-constraint catalyst test pass (`baseline`, `catalyst_A_only`, `catalyst_B_only`, `catalyst_A_and_B`).
  2. Every breakthrough scenario produces a matched no-breakthrough counterfactual; `auto_promote` is hard-coded `false`.
  3. VoidCity export produces a valid signed **Fusion Evidence Envelope** (metadata + bounds + provenance + SHA-256, never raw solver internals).
- **Kill criterion:** Any automatic claim promotion, flattened DBE record types, or missing counterfactual branch.
- **Stop-before-deploy:** Local tests only.
- **Copy-paste prompt (P6):**
  > Execute Phase P6. Implement the DBE milestone dependency graph (keeping Atlas pathways, open issues, and claims distinct), the Flywheel catalyst bridge (`cohort-600-v1` preserved, `auto_promote: false`), the 4-branch joint-constraint test, and the VoidCity Fusion Evidence Envelope exporter. Return `TEST_RECEIPTS/p6-receipt.json` and stop.

### Phase P7 — Cloud Deployment Blueprint, Cost Gates & NSF-Ready Dataset Export (Plan Only — Stop Before Deploy)
- **Goal:** Generate Terraform / Cloud Run / Firebase / Hugging Face Dataset export templates with **environment variable NAMES only**, strict job admission ceilings (because GCP billing alerts alone do not stop spend), and an export script that packages validated runs into an open Parquet/JSONL + IMAS-mapped dataset card ready for Hugging Face / NSF-style grant submission.
- **Files to create:** `deploy/gcp-cloudrun.yaml.template`, `deploy/firebase.rules`, `deploy/cost-admission-gate.ts`, `src/export/dataset-card-generator.ts`, `tests/cost-gate.test.ts`.
- **Acceptance tests:**
  1. Cost admission gate rejects any job exceeding operator-configured CPU-seconds or dollar ceiling.
  2. Zero secret values or API keys appear in any template or test receipt.
  3. Dataset export passes schema + license + provenance + SHA-256 checks.
- **Kill criterion:** Any live cloud deployment, credential value in repo, or missing cost admission gate.
- **Stop-before-deploy:** **HARD STOP.** Present deployment checklist and cost summary to Oscar for explicit approval before provisioning any cloud resource.
- **Copy-paste prompt (P7):**
  > Execute Phase P7. Generate the Cloud Run, Firebase, and Hugging Face dataset-export templates (env var NAMES only), implement and test the job cost admission gate, and generate a sample dataset card from Tier-0 receipts. Run `tests/cost-gate.test.ts`, emit `TEST_RECEIPTS/p7-receipt.json`, and STOP for operator approval before any cloud provisioning.
