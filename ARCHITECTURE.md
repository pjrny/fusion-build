# Fusion Build Architecture — Pixel-as-Hypergraph & SDBES V4 R2 Contract

## 1. Plain-Language Summary

Think of a fusion power plant like a Russian nesting doll made of smart pixels. From the outside (for VoidCity or a grid model), one reactor is **one parent pixel** with a single ID and clean external numbers: how much electricity it produces, how much fuel and material it needs, how reliable it is, and how uncertain those numbers are. Open that parent pixel up, and it expands into **six child pixels** (Core Plasma, Edge/Divertor, Magnets, Blanket/Neutronics, Tritium Cycle, and Plant Recirculation) connected by exact physics equations ("hyperedges").

Each child pixel only lets **one approved simulator** write to a given number (so two models can't overwrite each other), and any number we haven't simulated yet stays honestly blank (`null`) instead of fake zero. When the children report back up to the parent, the parent checks that no watt of power or gram of tritium was invented or double-counted.

---

## 2. Mathematical Model: Multiscale Directed Hypergraph with Sparse Tensor Channels

Let the fusion simulation world be a multiscale directed hypergraph:
$$\mathcal{G} = (\mathcal{V}, \mathcal{E}, \mathcal{H}, \mathcal{W})$$

- **Nodes ($v \in \mathcal{V}$, "Pixels"):** Typed entities at one operating point and time step $k$. Each pixel carries a sparse state tensor $X_v(k)$ indexed by named physical channels (IMAS/OMAS paths) plus uncertainty intervals and evidence tiers.
- **Hierarchy ($\mathcal{H}$):** A parent composite pixel $v_P$ expands into child pixels $\{v_{c_1}, \dots, v_{c_m}\}$. Aggregation $\Pi: \{X_{v_c}\} \to X_{v_P}$ must satisfy exact conservation:
  - Extensive quantities (powers $P_{\text{fus}}, P_{\text{th}}, P_{\text{gross}}, P_{\text{recirc}}, P_{\text{net}}$, tritium mass flows, capital cost) sum **once** across disjoint child owners.
  - Intensive/ratio quantities ($Q_{\text{sci}}, Q_{\text{eng}}, Q_{\text{wall}}, T_i, n_e, B_0$) are **recomputed** from aggregated extensive totals (never averaged directly — enforcing the exact mediant bound for fleets).
- **Hyperedges ($e \in \mathcal{E}$):** Multi-way coupling equations linking 2 or more pixels (e.g., Power Balance linking Core Plasma + Blanket + Plant Recirculation; Exhaust Coupling linking Core Plasma + Edge/Divertor + Impurity Seeding).
- **Single-Writer Map ($\mathcal{W}$):** Maps every `(pixel_id, channel, field)` to **at most one** active solver ID per run. Any write from a non-owner returns `REJECTED_WRITER_CONFLICT` and rolls back the transaction atomically.
- **Null-Not-Zero Invariant:** Unmodeled channels hold `null` (`None`). Downstream equations that require a `null` input propagate `null` or mark the output `UNMODELED` rather than substituting `0`.

### Composite Fusion Reactor Pixel Decomposition

| Pixel Role | Subsystem | Primary IMAS/OMAS IDS Mapping | Authoritative Writer (Tier-0 → Tier-2) |
|---|---|---|---|
| **Parent** | `reactor_composite` | `summary` + `plant_balance` (custom extension) | Aggregator (read-only over children; recomputes $Q_{\text{sci}}, Q_{\text{eng}}, Q_{\text{wall}}$) |
| **Child 1** | `core_plasma` | `core_profiles`, `core_sources`, `core_transport` | Tier-0 exact kernel → TORAX / FUSE.jl |
| **Child 2** | `edge_divertor` | `edge_profiles`, `edge_transport`, `divertors` | Tier-0 scaling / Park sensitivity → Hermes-3 / SOLPS-ITER (licensed) |
| **Child 3** | `magnets_equilibrium` | `equilibrium`, `pf_active`, `tf` | Tier-0 bounds → FreeGS (tokamak) / DESC, VMEX (stellarator) |
| **Child 4** | `blanket_neutronics` | `wall`, `blanket` (extension) | Tier-0 $M$ multiplier → OpenMC + Paramak |
| **Child 5** | `tritium_cycle` | `fuel_cycle` (extension) | Tier-0 burn fraction → FESTIM / TMAP8 |
| **Child 6** | `plant_recirculation` | `plant_balance` (extension) | Tier-0 exact plant balance → PROCESS |

---

## 3. Four-Tier Fidelity Ladder (Tiers 0–3)

| Tier | Description | Runtime | Exactness & Role |
|---|---|---|---|
| **Tier 0** | Exact rational algebraic kernel (`reference/fusion_pixel.py`) | Local Python / Node / Cloud Run (<10 ms) | **Active now.** Enforces ignition fraction $f_\alpha = Q/(Q+5)$, confinement sensitivity, fast-alpha loss, $Q_{\text{eng}} \le \eta_{\text{th}}/f_{\text{pump}}$, $Q_{\text{wall}}$, and fleet mediant bound. |
| **Tier 1** | 0-D / 1.5-D fast physics & systems codes (TORAX, PROCESS, FreeGS, DESC, VMEX, FESTIM, TMAP8) | Isolated containers (Cloud Run Jobs or Tailscale workers: TESTIVAL / Wolf / Mac) | **Disabled until P4 gate.** Populates radial profiles, equilibrium geometry, tritium inventory, and plant sizing. |
| **Tier 2** | 2-D / 3-D high-fidelity solvers (Hermes-3, OpenMC+Paramak, ASCOT5; licensed comparators SOLPS-ITER, GENE, TRANSP as offline artifacts) | Cloud Batch / HPC / Tailscale workstation; licensed codes imported only as signed offline receipts | **Disabled until P4/P5 gate.** Resolves divertor detachment, 3-D neutron TBR, and fast-alpha wall loads (e.g. Helios 4.9 MW/m² peak). |
| **Tier 3** | Experimental & benchmark validation layer (FAIR-MAST, TokaMark, Fusion Equilibrium Challenge, TCV-X21, VEQDB, OpenSTEP) | Read-only Cloud Storage / HF Datasets + provenance checks | **Disabled until P5 gate.** Calibrates and falsifies Tier 0–2 models; never conflates simulation-derived data (OpenSTEP) with shot data. |

---

## 4. Coordinator & Coupling Choice

- **Inside Fusion Build (headless):**
  - **Outer workflow / job coordinator:** TypeScript (Node 22) API & manifest runner (matches AI Studio Build mode and VoidCity's deterministic transaction/receipt style).
  - **Physics co-simulation bus (when two solvers must step together):** **HELICS** as the primary co-simulation coordinator for multirate discrete/continuous federates, with **FMI 3.0 / SSP** as the component packaging standard for physical modules. **mosaik** is retained as a lightweight Python comparison option; **preCICE** is reserved only for tightly coupled 2-D/3-D mesh boundary exchange (e.g. MHD ↔ thermal-structural) on a single compute host — never over HTTP queues.
- **Boundary to VoidCity:** Fusion Build does **not** import VoidCity internals (public `pjrny/voidcity` is a small Cloudflare Worker skeleton; the private/uploaded VoidCity v1 build runs its own TypeScript coordinator). Instead, Fusion Build exports a **signed Fusion Evidence Envelope** (JSON + SHA-256) that VoidCity consumes as a read-only civil-energy scenario input.

---

## 5. SDBES V4 R2 Crosswalk

Directly adopts `pjrny/DBE_V0` `docs/SDBES/V4_R2_CAUSAL_DYNAMICS_MODEL_COMPOSITION.md` and `V4_R2_SCHEMA_TEMPLATE.json` (commit `e5be4c04`):

| SDBES V4 R2 Concept | Fusion Build Implementation |
|---|---|
| *Preserve information first. Aggregate second. Simulate last.* | Raw child pixel channels and solver receipts are stored verbatim before parent aggregation; no lossy pre-averaging. |
| Canonical dynamics $x_{k+1} = F_k(x_k, u_k, z_k; \theta, m)$ | Each pixel step records endogenous state $x$, control/seeding $u$, exogenous disturbance $z$, parameters $\theta$, and regime/family $m$. |
| Separated Jacobians $(A_k, B_k, E_k, G_k, H_k, D_k)$ | Sensitivity sweeps (e.g. Park et al. $\lambda_q$ factor $k$, confinement drop $\delta$, alpha loss $f_{\alpha,\text{loss}}$) tag which Jacobian they probe. |
| V4 → V2 Evidence Object return | Every simulation receipt emits `evidence_label` (`VERIFIED / PLAUSIBLE / SPECULATIVE / UNKNOWN`) and repo `tier` (`PROVED / CONDITIONAL / OPEN / SEMANTICALLY UNVERIFIED`). A run **cannot** self-upgrade a DBE claim or mark an open issue solved. |
| Six independent metric groups | Every run receipt carries `metrics.scientific`, `metrics.forecast`, `metrics.causal`, `metrics.economic`, `metrics.infrastructure`, `metrics.computational` separately; no composite score overrides a conservation violation. |

---

## 6. VoidCity Fusion Evidence Envelope (Export Schema)

```json
{
  "envelope_version": "fusion-evidence-v0.1",
  "envelope_id": "ENV-TOK-675-20261229-001",
  "source_build": "fusion-build@0.1.0",
  "sdbes_ruleset": "V4_R2",
  "fusion_family": { "atlas_id": "A01", "name": "tokamak", "pack_validated": true, "tier": "tier0_exact_kernel" },
  "operating_point": {
    "p_fus_mw": "675",
    "q_sci": "1000",
    "q_eng_range": ["1.92", "6.36"],
    "q_wall_range": ["4.20", "13.23"],
    "major_radius_m_range": ["5.4", "6.7"],
    "conditional_park_2x_radius_m_range": ["8.55", "10.65"]
  },
  "unmodeled_fields_null": ["edge_divertor.q_peak_mw_m2", "blanket_neutronics.tbr", "tritium_cycle.startup_inventory_kg"],
  "evidence_grade": { "label": "PLAUSIBLE", "repo_tier": "CONDITIONAL", "auto_promote": false },
  "provenance": {
    "dbe_v0_commit": "768ceba",
    "kernel_sha256": "<sha256>",
    "receipt_sha256": "<sha256>"
  }
}
```
