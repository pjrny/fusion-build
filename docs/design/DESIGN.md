# Standalone Fusion Build for VoidCity: Architecture & Design Proposal

**Date:** 2026-12-29 (America/Chicago)  
**Status:** Design proposal + verified Tier-0 exact-arithmetic reference (`reference/fusion_pixel.py`). No external repo modified, no PR opened, no code installed.

---

## 1. Plain-Language Summary (What We Are Building and Why)

Instead of burying nuclear fusion inside a city-builder game, we are building a **standalone, physics-first fusion simulator** that uses VoidCity's best architectural idea: **"one pixel = a whole matrix or hypergraph of variables and equations."**

In plain English, a "Fusion Pixel" is **not a dot on a screen**. It is a self-contained digital twin of one fusion reactor operating point (for example, a 675 MW tokamak at `Q_sci = 1000`). Inside that single pixel live eight structured channels — core plasma, magnets/equilibrium, divertor exhaust, fast alpha particles, neutronics/blanket, tritium fuel cycle, plant power balance, and grid export — connected by **hyperedges** (multi-input conservation equations like power balance and tritium balance).

Because different fusion concepts have wildly different maturity, the simulator runs in **tiers**:
- **Tier 0 (Exact 0-D Arithmetic, runs in milliseconds):** Exact rational math (`fractions.Fraction`) that enforces every conservation law and reproduces all standing DBE/Q=1000 bounds without floating-point drift. If a subsystem model isn't built yet (like 2-D divertor exhaust or 3-D neutronics), its field is explicitly `null` — never silently `0`.
- **Tier 1 (0-D/1.5-D Reduced & Integrated Solvers, seconds to minutes):** Wraps `TORAX`, `PROCESS`, and `FUSE.jl` with explicit validity-domain bounds and extrapolation locks.
- **Tier 2 (2-D/3-D Specialist Physics Workers, minutes to hours on RunPod/HPC):** Calls `FreeGS`, `DESC`, `VMEX`, `SOLPS-ITER`, `Hermes-3`, `ASCOT5`, `OpenMC`+`Paramak`+`DAGMC`, `TMAP8`, and `FESTIM` using the ITER **IMAS/OMAS** data standard and **HELICS / mosaik / FMI 3.0.2** co-simulation boundaries.

When VoidCity needs fusion power for its post-2030 energy layer, the Fusion Build exports a **signed, scenario-labelled envelope** (`Q_sci`, `Q_eng`, `Q_wall`, net MW, availability, validity bounds, and evidence tier). VoidCity never invents fusion physics, and AI is never credited as an energy gain.

---

## 2. How "One Pixel = Wide Matrix / Hypergraph" Maps to Fusion

### Formal Data Model
A **Fusion Pixel** is a typed node bundle:
```
Pixel(id) = (concept_family, operating_point_id, C_1..C_8, metadata, receipt_sha256)
```
where the 8 typed channels (`C_1..C_8`) map to **IMAS Interface Data Structures (IDS)** wherever possible:

| # | Channel | Authoritative Writer (Target) | IMAS / OMAS Path | Key State Variables |
|---|---|---|---|---|
| 1 | `core_plasma` | Tier-0 kernel → `TORAX` / `FUSE.jl` | `summary.global_quantities`, `core_profiles` | `P_fus`, `P_aux`, `Q_sci`, `f_alpha`, `T_i/T_e`, `n_e`, `tau_E`, `H98` |
| 2 | `equilibrium_magnets` | `FreeGS` (tokamak) / `DESC`, `VMEX`, `SIMSOPT` (stellarator) | `equilibrium`, `pf_active`, `tf` | `R`, `a`, `B_0`, `I_p`, `kappa`, `delta`, `q_95`, coil stress/J_c |
| 3 | `edge_divertor` | `SOLPS-ITER` / `Hermes-3` | `edge_profiles`, `edge_transport` | `P_sep`, `P_sep/R`, `lambda_q`, `q_peak`, detachment state, `c_Ar`, `c_W` |
| 4 | `fast_particles` | `ASCOT5` | `distributions`, `nbi` | `f_alpha_loss`, wall alpha heat load (MW/m²), fast-ion pressure |
| 5 | `blanket_neutronics` | `OpenMC` + `Paramak` + `DAGMC` | `neutron_diagnostic` (+ extension) | `M_blanket`, `TBR`, DPA/FPY, nuclear heating, shielding |
| 6 | `tritium_cycle` | `TMAP8` / `FESTIM` | `gas_injection` (+ extension) | `f_b`, `f_b_eff = f_b/(1+k)`, startup inventory (kg), doubling time |
| 7 | `plant_power_balance` | Tier-0 kernel → `PROCESS` / `OMSimulator` (FMI) | `plant_power_balance_extension` | `P_th`, `P_gross`, `P_pump`, `P_recirc`, `P_net`, `Q_eng`, `Q_wall` |
| 8 | `voidcity_export_envelope` | Tier-0 kernel → `PyPSA` (grid) | VoidCity contract JSON | `scenario_only: true`, `ai_energy_gain_credit: 0`, `Q_sci/Q_eng/Q_wall`, validity bounds, evidence tier |

### Hyperedges (Why Pairwise Graphs Are Insufficient)
Fusion coupling equations are inherently **multi-input hyperedges** (implemented via `XGI` incidence structures at higher tiers):
1. **H1 — Core Alpha Power Balance:** `(Q_sci) -> f = Q_sci / (Q_sci + 5)` and knife-edge `d(ln Q)/d(ln x) = (Q + 5)/5`.
2. **H2 — Fast-Alpha & Ash Dilution:** `(Q_0, f_alpha_loss) -> Q_new = 5 / (5/Q_0 + f_alpha_loss)`; `(f_He) -> (1 - f_He/2) / (1 - 2 f_He)^2`.
3. **H3 — Exhaust-Core Coupling:** `(P_fus, P_aux, f_rad, R, lambda_q, c_Ar) -> q_peak <= q_limit` (this is what sets `R ≈ 5.4–6.7 m` baseline, and `8.55–12.80 m` under Park et al. narrowed `lambda_q`).
4. **H4 — Tritium Self-Sufficiency:** `(P_fus, TBR, f_b, k_puff, I_startup) -> doubling_time`.
5. **H5 — Plant Power Balance & Ceilings:** `(P_fus, Q_sci, M, eta_th, eta_H, f_pump, F_other) -> (Q_eng, Q_wall, P_net)` enforcing `Q_eng <= eta_th / f_pump`.
6. **H6 — Fleet Mediant Bound:** `{(P_fus_i, P_heat_i)} -> Q_fleet in [Q_min, Q_max]` (a network of pixels can never beat its best pixel).

### Six Hard Architectural Invariants
1. **Single authoritative writer per channel** — conflicting writes reject and roll back cleanly.
2. **Absent model = `null`, never `0`** — missing neutronics or divertor physics cannot silently look like zero loss.
3. **Never mix `Q_sci`, `Q_eng`, and `Q_wall`** — all three are mandatory typed fields on every plant-level output.
4. **Surrogate validity-domain locks** — ML/reduced models carry domain bounds, error quantiles, and artifact hashes; leaving bounds locks execution rather than silently extrapolating.
5. **Evidence labels on every number** — `VERIFIED`/`PLAUSIBLE`/`SPECULATIVE`/`UNKNOWN` mapped to `PROVED`/`CONDITIONAL`/`OPEN`/`SEMANTICALLY UNVERIFIED`.
6. **No AI energy gain credit** — AI/RL/surrogates optimize control or design speed; they never enter the energy ledger as a gain source.

---

## 3. Concept-Family Maturity Matrix (10 Families, Honest Gaps)

| Concept Family | Tier-0 Ready? | Primary Open Solvers | Benchmark Datasets | Honest Maturity & Gaps |
|---|---|---|---|---|
| **1. Conventional Tokamak** | Yes | `TORAX`, `FUSE.jl`, `PROCESS`, `FreeGS`, `SOLPS-ITER`, `Hermes-3`, `ASCOT5`, `OpenMC`, `TMAP8`/`FESTIM` | `FAIR-MAST`, `TokaMark`, `Fusion Equilibrium Challenge`, `VEQDB`, `TCV-X21`, `Gym-TORAX` | **High.** Best-supported path; exhaust (`lambda_q`, core W/Ar) and 2-D/3-D coupling remain key physics bottlenecks. |
| **2. Spherical Tokamak (ST)** | Yes | `FUSE.jl`, `PROCESS`, `FreeGS`, `Hermes-3`, `OpenMC` | `FAIR-MAST`, `TokaMark`, `OpenSTEP` (SPP-001 synthetic), `Fusion Equilibrium Challenge` | **Medium-High.** Must model center-column stress, limited inboard shielding, solenoid-free startup separately from conventional tokamaks. |
| **3. Stellarator** | Yes | `DESC`, `VMEX`, `SIMSOPT`, `OpenMC`+`Paramak`, `PROCESS` (partial) | W7-X published benchmarks, `VEQDB` | **Medium-High.** Strong 3-D equilibrium/coil optimization; fewer open 1.5-D whole-device integrated transport/plant stacks than tokamaks. |
| **4. Compact HTS / SMR-Style** | Yes | Same tokamak/ST solvers + `MOOSE` / `PyMagnet` for HTS coils | SPARC/ARC published design points | **Medium.** Exhaust binds before coil field (`R ≈ 5.4–6.7 m` unless divertor doubles); open HTS quench/stress magnet tooling is thin. |
| **5. Magnetic Mirror** | Partial (0-D) | `OpenMC`, basic 0-D end-loss / direct-converter models (Barr & Moir 1983) | WHAM / historical TMX-U literature | **Low-Medium.** Few open integrated mirror transport + end-plug codes; direct-converter efficiency must remain conditional. |
| **6. Field-Reversed Configuration (FRC)** | 0-D stub only | No mature open integrated FRC simulator identified | Literature scaling only | **Low (Honest Gap).** Treat as 0-D envelope with explicit `UNKNOWN`/`OPEN` flags until a validated open solver exists. |
| **7. Z-Pinch / DPF** | 0-D stub only | Early/small community MHD & circuit scripts only | Literature scaling only | **Low (Honest Gap).** High electrode erosion, rep-rate, and stability uncertainty; no mature open plant simulator. |
| **8. Magnetized Target Fusion (MTF)** | 0-D stub only | No mature open integrated MTF simulator identified | Literature scaling only | **Low (Honest Gap).** Liner implosion, rep-rate, and chamber clearing lack open validated codes. |
| **9. Laser / ICF** | Partial (0-D) | `IFE.jl` (FUSE ecosystem), `FLASH` (licensed), `OpenMC` | NIF target-physics publications (target gain != wall-plug `Q_eng`) | **Low-Medium.** Open target-physics/hydro codes are mostly restricted/export-controlled (`HYDRA` unavailable); wall-plug driver efficiency dominates `Q_eng`. |
| **10. Fusor / IEC** | 0-D stub only | Small educational PIC/trajectory codes only | Benchtop neutron-yield literature | **Very Low (Educational/Neutron Source).** Known thermalization/grid-loss physics prevents net-electric `Q_eng > 1`; keep strictly as educational/benchmark testbed. |

---

## 4. Tier-0 Reference Verification (`reference/fusion_pixel.py`)

A standalone Python Tier-0 kernel (`reference/fusion_pixel.py`) and 12-test suite (`reference/test_fusion_pixel.py`) were written using exact `fractions.Fraction` arithmetic. All 12 tests pass (`0.002s`), reproducing every standing DBE result:
- `Q_sci = 1000 => f = 200/201` (99.5025%, ignition minus 0.5%).
- Knife-edge sensitivity `201`: `-1%` confinement gives **exact `Q = 330`**; `-0.1%` gives **exact `Q = 832.5`**; `+0.5%` returns `IGNITED`.
- Control precision F-01a: `df = 4.9504e-5` for 1% `Q` change at `Q=1000` (`9.16×` tighter than `Q=100`).
- Fast-alpha loss: `0.5%` loss cuts `Q_sci = 1000` to **exact `500`**.
- Helium ash F-12 at 8.32%: multiplier `1.379` (matches `1.37–1.38`).
- 675 MW, `Q_sci = 1000` plant ledger:
  - EU-DEMO-like fixed: `Q_eng = 1.9177`, `Q_wall = 4.2021`
  - EU-DEMO-like scaled: `Q_eng = 2.8067`, `Q_wall = 6.1501`
  - He-pump ceiling (`F=0`): `Q_eng = 4.5116`, `Q_wall = 7.6861`
  - Helios-like fixed (preconceptual): `Q_eng = 4.9752`, `Q_wall = 10.3524`
  - Helios-like scaled (preconceptual): `Q_eng = 6.3579`, `Q_wall = 13.2294`
- `Q_eng = 1000` impossibility bounds: `f_pump < 0.05%` and `Q_sci > 4200`.
- Fleet mediant bound F-08, null-not-zero discipline, single-writer rollback, deterministic SHA-256 replay, and rejection of AI energy gain credit.

---

## 5. Hardware Fit

| Machine | Specs | Best Role in Fusion Build |
|---|---|---|
| **This Linux Box** | Persistent Linux container, CPU | Tier-0 exact kernel, CI/unit tests, `PROCESS` / `TORAX` (CPU) sweeps, `FreeGS`, `XGI` hypergraph orchestration, dataset ETL (`Parquet` / `IMAS`). |
| **Oscar's TESTIVAL PC** | Lenovo desktop, i7-9700 (8 cores), 32 GB RAM, Intel UHD 630 (no NVIDIA) | Local `TORAX`/`PROCESS`/`OpenMC` medium sweeps, local Lean 4 verification runner (QL-001/QL-006), local VoidCity UI preview. Avoid CUDA/GPU workloads. |
| **RunPod RTX 4090** | 24 GB VRAM NVIDIA GPU (on-demand) | JAX-accelerated `TORAX`/`DESC` batch optimization, `PhysicsNeMo` surrogate training (with validity-domain bounds), `Gym-TORAX` RL control experiments. |

---

## 6. Phased Build Plan with Pre-Registered Kill Criteria

| Phase | Deliverable | Hypothesis & Test | Pre-Registered Kill Criterion |
|---|---|---|---|
| **Phase A (Weeks 1–2): Core Kernel & Schema** | Standalone repo, Tier-0 Python exact kernel + `XGI` hypergraph + IMAS/OMAS schema + CI | All standing DBE numbers reproduce to 4+ significant figures; null-not-zero and rollback invariants hold under fuzzing. | Any floating-point drift on conservation laws, or any silent `0` for an absent subsystem model. |
| **Phase B (Weeks 3–5): Tokamak-First Tier-1 Chain** | Adapters for `TORAX` (core) + `PROCESS` (plant) + `FreeGS` (equilibrium) wired via `mosaik` or `HELICS`, benchmarked on `FAIR-MAST` / `Fusion Equilibrium Challenge` | Coupled 1.5-D core + 0-D plant reproduces our Phase 6 675 MW point and `Q_eng = 1.9–6.4` band within declared tolerances. | Adapter coupling diverges without clean rollback, or fails to reproduce benchmark shots within published EFIT/MAST error bars. |
| **Phase C (Weeks 6–8): Exhaust, Neutronics & Tritium** | Tier-2 offline worker envelopes for `Hermes-3`/`SOLPS-ITER` (exhaust), `OpenMC`+`Paramak` (TBR/M), `TMAP8`/`FESTIM` (tritium), `ASCOT5` (alphas) | Tests Park et al. narrowed-`lambda_q` sensitivity and core tungsten/argon radiation limits self-consistently. | Coupled 2-D edge + core radiation eliminates all `Q_sci = 1000` solutions below `R = 14 m` (if so, publish the kill prominently!). |
| **Phase D (Weeks 9–10): Stellarator Branch & Surrogate Locks** | Add `DESC`/`VMEX`/`SIMSOPT` + `FUSE.jl` cross-check; train bounded surrogates on RunPod RTX 4090 | Surrogates match worker outputs inside declared domain bounds and trigger extrapolation lock outside them. | Surrogate exceeds error quantile inside domain or fails to lock on out-of-domain queries. |
| **Phase E (Weeks 11–12): VoidCity Energy-Layer Bridge** | Export versioned, SHA-256-signed scenario envelopes to VoidCity + `PyPSA` grid dispatch | VoidCity consumes `P_net_MW`, `Q_eng`, `Q_wall`, duty cycle, and evidence tier without modifying physics or crediting AI gain. | Any VoidCity game-loop feedback mutating fusion physics parameters or stripping evidence/scenario labels. |

---

## 7. Decisions Needed from Oscar Before Coding Starts

1. **Repository name & location:** New standalone GitHub repo (e.g., `pjrny/voidcity-fusion` or `pjrny/fusion-sim`) vs. a subfolder inside `pjrny/DBE_V0` or `pjrny/voidcity`?
2. **Primary language/runtime:** Python-first kernel (matches `TORAX`, `PROCESS`, `DESC`, `SIMSOPT`, `OpenMC`, `XGI`, `mosaik`, `PyPSA`, plus thin JSON/TS bridge to VoidCity) vs. TypeScript kernel calling Python workers?
3. **Concept rollout order:** **Tokamak-first** (highest solver & benchmark maturity, directly tests our 675 MW / `Q_sci=1000` baseline) followed by stellarator (`DESC`/`SIMSOPT`) and ST (`OpenSTEP`/`FAIR-MAST`), keeping FRC/Z-pinch/MTF/ICF/fusor as honest Tier-0 envelopes until open solvers mature?
4. **Co-simulation bus:** Start with lightweight **mosaik** (pure Python) + **IMAS/OMAS** JSON/NetCDF artifacts, or adopt **HELICS** + **FMI 3.0.2** from Day 1?
