# fusion-build

Siloed fusion simulation build for the DBE / Q=1000 research program.

- One "pixel" is a typed node in a multiscale hypergraph; a reactor is a composite pixel of subsystem pixels.
- Tier 0 is an exact-arithmetic kernel (`fusion_build/kernel.py`, originally `reference/fusion_pixel.py`) that reproduces the DBE paper's standing numbers.
- Results are comparable across GitHub (source of truth), Supabase (run ledger), Hugging Face (datasets) and Cloudflare (hub and worker results).
- Gains are always reported separately: Q_sci = P_fus/P_heat, Q_eng (net electric), Q_wall (whole plant). AI is never counted as energy gain.

Start with `START_HERE_AI_STUDIO.md`. Status: P1 registry and composites, model-discrepancy layer, P2 headless workbench API, and P3 hub bridge plus outbound Tailscale workers. Nothing here is a validated reactor design.

## How to run

Python 3.11+:

```bash
python -m pip install -e ".[dev]"
python -m unittest discover -s reference -v
python -m pytest tests -q
python -m fusion_build.generate_results
python -m fusion_build.run --request req.json
python -m fusion_build.workbench families
python -m fusion_build.workbench run --family tokamak --p-fus-mw 675 --q-sci 1000 --plant-config eu_demo_fixed
python -m fusion_build.api
python -m fusion_build.mock_hub
python -m fusion_build.hub_bridge --once
python -m fusion_build.worker --worker-id fusion-worker-testival-ubuntu --once
```

The workbench API binds `0.0.0.0:8790`. CLI commands `families`, `packs`, `run`, `result`, and `sensitivity` match the HTTP routes. The mock hub binds `127.0.0.1:8791` for local dry-runs. Live hub polling requires `FUSION_HUB_AGENT_TOKEN` and a registered agent identity; tests never call the live Worker.

Example request:

```json
{
  "request_id": "req-tok675-001",
  "requester": "voidcity",
  "family": "tokamak",
  "parameters": {"p_fus_mw": 675, "q_sci": 1000, "plant_config": "eu_demo_fixed"},
  "idempotency_key": "idemp-tok675-001"
}
```

Workbench (static TypeScript):

```bash
cd web
npm install
npm run dev
```

## Per-platform roles

| Platform | Role in this build |
|---|---|
| **GitHub** | Source of truth. Code, committed `results/`, and the Pages workbench. |
| **Supabase** | Run ledger. Schema lives in `supabase/migrations/0001_init.sql`. This repo does **not** connect to Supabase. |
| **Hugging Face** | Public dataset later. Local JSONL layout and card live under `hf/`. This repo does **not** upload. |
| **Cloudflare** | Hub and worker-result envelopes. The P3 client speaks HAG v0.2.0. Tests use a mock hub. This repo does **not** deploy or register agents on the live Worker. |

GitHub Pages publishes `web/` from `main` via `.github/workflows/pages.yml`. If Pages is not enabled yet, turn it on in the repository settings (Source: GitHub Actions).

## Controlling the build from 3rd brain or the hub

3rd brain, VoidCity, or Cloudflare can send a typed control request. The same document works as:

- HTTP `POST /control` on the workbench (`0.0.0.0:8790`)
- a JSON body inside a live HAG `TASK` or `MESSAGE` envelope addressed to `fusion-node1`
- a `TASK` addressed to a Tailscale worker (`fusion-worker-wolf`, `fusion-worker-testival`, `fusion-worker-testival-ubuntu`)

Schema: `schemas/hub_request.schema.json`. Legacy run requests without `request_type` are treated as `run_composite`.

| `request_type` | What it does |
|---|---|
| `run_composite` | Runs a family composite through the workbench and returns separate `Q_sci` / `Q_eng` / `Q_wall` plus the export-layer hub envelope. |
| `get_result` | Returns a stored run by `run_id`. |
| `list_families` | Lists the ten family packs and whether each is enabled. |
| `sensitivity` | Returns sensitivity ranks and discrepancy bands for a stored run. |
| `cancel` | Cancels a queued or leased job. A committed Tier-0 run returns `ALREADY_COMMITTED`. |
| `submit_hypothesis` | Stores a Co-Scientist hypothesis as `SPECULATIVE` / `UNVALIDATED`. `auto_promote` is always `false`. It is never written as a run result. |

Example `run_composite` from 3rd brain:

```json
{
  "request_type": "run_composite",
  "request_id": "req-tok675-001",
  "requester": "third-brain",
  "family": "tokamak",
  "parameters": {"p_fus_mw": 675, "q_sci": 1000, "plant_config": "eu_demo_fixed"},
  "idempotency_key": "idemp-tok675-001"
}
```

Example `submit_hypothesis`:

```json
{
  "request_type": "submit_hypothesis",
  "request_id": "hyp-001",
  "requester": "co-scientist",
  "idempotency_key": "idemp-hyp-001",
  "hypothesis": {
    "title": "Helium pumping ceiling binds Q_eng",
    "claim": "Q_eng stays below the pump ceiling even if Q_sci rises.",
    "family": "tokamak"
  }
}
```

Auth for hub traffic is a bearer agent token in `FUSION_HUB_AGENT_TOKEN`. Optional companions: `FUSION_HUB_AGENT_ID`, `FUSION_HUB_BASE_URL`, `FUSION_HUB_CHANNEL`. Never commit token values or account IDs.

Workers poll the hub **outbound**. They do not need inbound ports. Heartbeats advertise which family packs and tiers the machine can run (today: tokamak at Tier 0). Leases expire; retries replay a committed idempotency key. Launch examples live in `scripts/windows/` and `scripts/linux/`. Optional Tailscale Serve of the workbench on port `8790` is secondary and tailnet-only; see `docs/P3_HUB_AND_WORKERS.md`.

Live hub facts that matter for operators: HAG v0.2.0 uses `general` / `general`, `fusion-node1` is not registered on gateway `main`, and gateway PR #6 is still open. Oscar must register the fusion agent token on the hub before a live poll can succeed.

## What is validated

- Tier-0 exact rational kernel: alpha heating fraction, knife-edge confinement, fast-alpha loss, plant Q_eng/Q_wall ledgers, Q_eng=1000 bounds, fleet mediant bound.
- Null-not-zero, single-writer rollback, separate gains, AI energy-credit rejection.
- Conventional tokamak pack at Tier 0 only (0-D power balance).
- All 146 registry tools carry typed family, role, license, maturity tier, and open/closed metadata.
- Composite reactors use seven subsystem pixels with one writer per quantity.
- Reduced-model outputs carry a Kennedy-O'Hagan discrepancy term. `delta.low/high` are additive residuals around the point value; absolute bounds are stored separately. Real calibrations are TODO entries against named sources (including the Fusion Equilibrium Challenge, 9,121 DIII-D and MAST shots, referenced only). Uncalibrated results stay `UNVALIDATED`.

## What is NOT validated

- No Tier-1/2 solvers (TORAX, PROCESS, FreeGS, DESC, OpenMC, FESTIM, Hermes-3, …) are enabled.
- Spherical tokamak, stellarator, compact HTS, mirror, FRC, Z-pinch/DPF, MTF, laser/ICF, and fusor/IEC packs are `DISABLED_UNTIL_VALIDATED` and return UNKNOWN.
- Divertor heat flux, TBR, tritium inventory, magnet equilibrium, and capital cost are unmodeled (`null`).
- No real shot or high-fidelity residual has been ingested. Delta bands are uncalibrated priors, not measurements.
- Exhaust-limited radius, Park et al. sensitivity, and 2-D/3-D coupling are not solved in this phase.
- No live Cloudflare, Supabase, Hugging Face, Tailscale, or DNS changes are made here. The hub client and workers are implemented; live polling waits on operator registration of `fusion-node1` and worker identities.
- A passing Tier-0 receipt does not mark any DBE claim solved.
