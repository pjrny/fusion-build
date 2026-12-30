# fusion-build

Siloed fusion simulation build for the DBE / Q=1000 research program.

- One "pixel" is a typed node in a multiscale hypergraph; a reactor is a composite pixel of subsystem pixels.
- Tier 0 is an exact-arithmetic kernel (`fusion_build/kernel.py`, originally `reference/fusion_pixel.py`) that reproduces the DBE paper's standing numbers.
- Results are comparable across GitHub (source of truth), Supabase (run ledger), Hugging Face (datasets) and Cloudflare (hub and worker results).
- Gains are always reported separately: Q_sci = P_fus/P_heat, Q_eng (net electric), Q_wall (whole plant). AI is never counted as energy gain.

Start with `START_HERE_AI_STUDIO.md`. Status: P1 registry and composites, model-discrepancy layer, and P2 headless workbench API. Nothing here is a validated reactor design.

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
```

The workbench API binds `0.0.0.0:8790`. CLI commands `families`, `packs`, `run`, `result`, and `sensitivity` match the HTTP routes.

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
| **Cloudflare** | Hub and worker-result envelopes. Local files follow `HUB_BRIDGE_CONTRACT.md`. This repo does **not** call the hub. |

GitHub Pages publishes `web/` from `main` via `.github/workflows/pages.yml`. If Pages is not enabled yet, turn it on in the repository settings (Source: GitHub Actions).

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
- No live Cloudflare, Supabase, Hugging Face, Tailscale, or DNS changes are made here.
- A passing Tier-0 receipt does not mark any DBE claim solved.
