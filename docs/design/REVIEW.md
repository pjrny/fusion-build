# Review of Kimi / ChatGPT Inputs for the Standalone Fusion Build

**Date:** 2026-12-29 (America/Chicago)  
**Scope:** Read-only forensic audit of the five attached files in `/workspace/dbe/fusion-build/inputs/`, reconciled against `pjrny/voidcity`, `pjrny/DBE_V0` (`feature/research-grade-physics`), and our 129-item fusion simulator inventory (`/workspace/dbe/sim-inventory/inventory.json`).

---

## 1. Plain-Language Summary

All five attachments are genuinely useful architectural thinking—none of the fusion or co-simulation tools they cite are fabricated, and zero checked links are dead (29 HTTP 200, 2 HTTP 403 on real sites that block curl). However, **all of them were designed for VoidCity as a civilization/city-builder first**, with nuclear fusion treated as a late post-2030 add-on. None of their reference code simulates plasma physics, and they omit over 120 open fusion codes and datasets that we already vetted.

The right move is to **adopt their strongest software-engineering architecture** (the "pixel = typed node bundle + hypergraph" model, single authoritative writer per quantity, exact rational arithmetic at Tier 0, explicit validity bounds with extrapolation locks, and HELICS/mosaik/FMI 3.0.2 co-simulation contracts) and **pair it with our vetted fusion physics stack and standing DBE/Q=1000 results**.

---

## 2. File Provenance, Deduplication, and SHA-256 Verification

### Attribution (honest check)
None of the five files carries an explicit author signature saying "Written by ChatGPT" or "Written by Kimi." One concrete clue exists:
- `4a7829d2…zip/START_HERE_AI_STUDIO_AND_KIMI.md` opens with `## Instruction to Kimi / Google AI Studio`, meaning `4a7829d2…zip` (v0.2.0) — and its predecessor `c34386fa…zip` (v0.1.0), whose files are copied verbatim inside `4a78` — were written **as a handoff *to* Kimi / Google AI Studio** (most likely by ChatGPT or another planning assistant, though not explicitly signed).
- `fbfff8a7…md` (77 KB, *"VoidCity: Scalable World, Scientific Simulators, and 2500 Campaign Blueprint"*) is a separate blueprint using `<callout icon="verified-check">` blocks; its author is not stated in the file.

### Deduplication & SHA-256 checks
| Input File | Size | SHA-256 (prefix) | Identity / Duplicate Check | Internal SHA256SUMS.txt |
|---|---:|---|---|---|
| `c34386fa…zip` | 48,185 B | `58916bc2…` | Federation research bundle v0.1.0 (9 files) | **8/8 OK** |
| `1b178b0f…md` | 58,050 B | `c7e22376…` | **Byte-for-byte identical** to `c34386fa…zip/VOIDCITY_FEDERATED_SIMULATION_RESEARCH.md` | Matches |
| `966c6a83…csv` | 12,332 B | `eff4796d…` | **Byte-for-byte identical** to `c34386fa…zip/solver_catalog.csv` and `4a7829d2…zip/previous_solver_catalog.csv` | Matches |
| `4a7829d2…zip` | 50,766 B | `b23a07d8…` | Modular enhancement handoff v0.2.0 (16 files) | **15/15 OK** |
| `fbfff8a7…md` | 78,709 B | `164b87f1…` | Standalone 2500 Campaign Blueprint (not in either zip) | N/A |

---

## 3. Reference Test Results (Run in Scratch Copies)

| Script | Bundle | Invocation | Result | Comparison vs. Bundle Receipts |
|---|---|---|---|---|
| `verify_reference_fixtures.py` | `c343` (v0.1.0) | `python3 verify_reference_fixtures.py` | **PASS (exit 0)** | Matches `reference_fixture_receipt.json`. Synthetic exact arithmetic only (market equilibrium p=26, q=68, Leontief 2×2, ballot, transfers). Zero fusion physics. |
| `build_registry.py` | `4a78` (v0.2.0) | `python3 build_registry.py` | **PASS (exit 0)** | Prints `86 candidate registry entries; 69 retained; 17 added`. Rebuilds `solver_registry_v02.{csv,json}`. |
| `reference/test_district.py` | `4a78` (v0.2.0) | `python3 -m unittest reference/test_district.py` (from bundle root) | **FAIL (exit 1)** | `ModuleNotFoundError: No module named 'district'` — broken relative import when run from root. |
| `reference/test_district.py` | `4a78` (v0.2.0) | `cd reference && python3 -m unittest test_district.py -v` | **PASS 9/9 (exit 0, 0.002s)** | Matches `green-test-receipt.txt` (9/9 ok). `red-test-receipt.txt` was their pre-implementation TDD baseline (9/9 fail). Fictional factory/household electricity market only — zero fusion physics. |

---

## 4. What Each Input Got Right (Worth Keeping)

### From `c343` (v0.1.0) & `4a78` (v0.2.0)
1. **Formalizing the "Pixel" as a Hypergraph Node:** Explicitly defines a pixel as a *stable interaction ID* inside a *"multiscale dynamic directed hypergraph with heterogeneous state spaces and sparse tensor-valued interactions"* — NOT a screen pixel and NOT a single scalar. Recommends **XGI** (Python hypergraphs) and **GraphBLAS** (sparse incidence algebra).
2. **Co-simulation & Boundary Standards:** Identifies **HELICS**, **mosaik**, **FMI 3.0.2**, **SSP 2.0.1**, **preCICE**, and **OMSimulator/OpenModelica** — all verified, active, open-source standards missing from our fusion-only inventory.
3. **Deterministic Kernel & Transactional Correctness:** Single authoritative writer per quantity, exact rational/integer arithmetic (`fractions.Fraction`) for conservation laws, explicit rollback on non-convergence or writer conflict, and SHA-256 receipts.
4. **New Verified Fusion Dataset:** Surfaces the **Fusion Equilibrium Challenge** (`https://fusion-equilibrium-challenge.sophelio.io/data/`, 9,121 DIII-D and MAST shots in Parquet, CC-BY-4.0) — a real, open-access multi-machine benchmark we did not previously have.
5. **DBE Provenance Hygiene:** `dbe_source_index.json` pins exact commit SHAs of `pjrny/DBE_V0` (`8b795e71`, `41e0122f`, `e5be4c04`), including our new `E-EXH`, `E-BURN`, and `E-PLANT` claims, and marks all open issues `NOT_ASSERTED_SOLVED`.

### From `fbfff8a7.md` (77 KB Blueprint)
1. **Explicit Q-Hype Warning:** Correctly warns that a headline like "Q=1000" is insufficient without driver/recirculating power, duty cycle, component lifetime, tritium supply, availability, and capital cost.
2. **Four-Gate Progression (F1–F4):** Clean staging from **F1** plasma/target → **F2** integrated plant (net electricity) → **F3** durable plant (materials, lifetime, tritium, availability) → **F4** system/commercial (cost, grid value, regulation).
3. **Surrogate Validity Domains & Extrapolation Locks:** Surrogates must ship with training bounds, error quantiles, worker version, and artifact hash; leaving the domain triggers an extrapolation lock rather than silent extrapolation.
4. **No Arbitrary Technology Multipliers:** Scientific progress expands the validated operating domain rather than granting magic multipliers (aligned with our rule that AI is never counted as an energy gain).

---

## 5. Specific Errors, Gaps, and Overclaims

1. **Broken root-level test import in `4a78`:** `reference/test_district.py` uses `from district import ...` without package qualification, failing when invoked from the bundle root.
2. **Zero Fusion Physics in Reference Code:** Neither `verify_reference_fixtures.py` nor `reference/district.py` implements any fusion equation. Both are toy market/city-accounting fixtures.
3. **Thin Fusion Tool Coverage (8 vs. 129):** `c343`/`4a78` list only 8 fusion-specific tools (`IMAS`, `Fusion Equilibrium Challenge`, `TokaMark`, `OpenSTEP`, `PROCESS`, `FUSE`, `SIMSOPT`, `DESC`). They omit `TORAX`, `SOLPS-ITER`, `Hermes-3`, `OpenMC`, `Paramak`, `DAGMC`, `TMAP8`, `FESTIM`, `ASCOT5`, `FreeGS`, `VMEX`, `FAIR-MAST`, `TCV-X21`, `VEQDB`, and `Gym-TORAX`.
4. **Hidden Alternative-Concept Gap in `fbfff8a7.md` Section 16:** Proposes six prototype families including FRC (`Compact-4`), sheared-flow Z-pinch (`Flow-Z5`), and laser ICF (`Pellet-6`), and describes *"dedicated compact-toroid reduced models"* and *"pulsed stability/circuit response surfaces"* without naming a single actual open-source simulator for those three families. In reality, our audit found **no mature open-source simulators for FRC, MTF, or pulsed-power fusion**, and only early/small tools for Z-pinch and fusors.
5. **No Quantitative Q-Separation or Standing Bounds:** `fbfff8a7.md` warns qualitatively about "Q=1000" but omits the exact mathematical definitions and standing bounds we proved in DBE (`f = Q_sci/(Q_sci+5)`, `Q_eng <= eta_th/f_pump`, `Q_eng = 1.9–6.4` and `Q_wall = 4.2–13.2` at 675 MW, `R ≈ 5.4–6.7 m`, fleet mediant bound, and fast-alpha loss `Q_new = 5/(5/Q_0 + f_loss)`).
6. **VoidCity Repo Reconciliation Mismatch:** Both `fbfff8a7.md` and `4a78` assume a large uploaded `voidcity-v1-main` codebase with `CityWorld`, P0–P9 coordinator, BigInt ledgers, and Tensor-25. However, the live GitHub repository `pjrny/voidcity` is currently a minimal Cloudflare Worker TypeScript skeleton (`src/types/vector.ts`, `src/simulation/equations.ts` with `populationFlow` and `movementRate`). The Fusion Build must therefore not hard-code dependencies on unpublished `voidcity-v1-main` internals; it should expose a clean standalone contract instead.

---

## 6. Link-Check & Registry Diff Summary

- **URLs link-checked from Kimi/ChatGPT inputs:** 31 unique fusion/co-simulation URLs.
  - **29 HTTP 200** (all verified real, active repositories/docs/papers).
  - **2 HTTP 403** (`mooseframework.inl.gov` and `nationalacademies.org` — both real sites that block curl).
  - **0 HTTP 404** (zero dead links dropped, zero fabricated tools).
- **Merged Registry (`fusion_registry.json` & `fusion_registry.csv`):**
  - **146 total entries**
  - **120** from our vetted DBE inventory only (`ours`)
  - **9** overlapping entries (`both`: MOOSE, IMAS [2 entries], TokaMark, OpenSTEP, PROCESS, FUSE.jl, SIMSOPT, DESC)
  - **17** genuinely new verified entries from the inputs (`inputs`: Fusion Equilibrium Challenge, HELICS, mosaik, FMI 3.0.2, SSP 2.0.1, preCICE, TrickHLA, XGI, GraphBLAS, SciPy solve_ivp, SUNDIALS ARKODE/IDA, PETSc TS, OMSimulator/OpenModelica, PyPSA, ASSUME, NVIDIA PhysicsNeMo, ODD Protocol)
