"""Tier-0 exact-arithmetic kernel for the Fusion Build.

Moved from ``reference/fusion_pixel.py`` so the installable package is the
source of truth. ``reference/fusion_pixel.py`` re-exports this module so the
original oracle tests keep passing.

Implements the "one pixel = typed node bundle + hypergraph of coupling equations"
concept for fusion energy using Python's exact rational arithmetic
(fractions.Fraction) at Tier 0.

Architectural invariants:
  1. Single authoritative writer per state channel/quantity.
  2. Absent model = None (never silently coerced to 0).
  3. Never mix Q_sci, Q_eng, and Q_wall; all three are typed fields.
  4. Out-of-domain / invalid inputs reject and roll back without mutating state.
  5. Deterministic canonical JSON + SHA-256 receipt digest for every evaluation.
  6. AI/ML is never credited as an energy gain source.

All standing physics constants come from pjrny/DBE_V0 (unified.tex, Phase 2/7/8
plant ledgers: Kembleton 2022 EU-DEMO, Sorbom 2015 ARC, Swanson 2026 Helios).
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from fractions import Fraction as F
import hashlib
import json
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ---- Exact standing D-T and plant-ledger constants (rational) ----
KEMBLETON_M = F(127, 100)         # 1.27 blanket energy multiplication
KEMBLETON_ETA_TH = F(375, 1000)   # 0.375 thermal efficiency
KEMBLETON_ETA_H = F(40, 100)      # 0.40 heating wall-plug efficiency
KEMBLETON_F_PUMP = F(10, 100)     # 0.10 helium coolant pumping fraction
# Residual fixed loads at EU-DEMO 2000 MW, Q=40 (P_th = 2482 MW): 450 - 125 - 0.10*2482 = 76.8 MW
EU_DEMO_P_TH_REF = KEMBLETON_M * F(4, 5) * F(2000) + F(1, 5) * F(2000) + F(2000, 40)
EU_DEMO_F_OTHER = F(450) - F(125) - KEMBLETON_F_PUMP * EU_DEMO_P_TH_REF  # exact 384/5 = 76.8 MW

# ARC-derived blanket multiplication (Sorbom 2015 Table 1)
ARC_M = (F(708) - F(1, 5) * F(525) - F(386, 10)) / (F(4, 5) * F(525))
ARC_ETA_TH = F(46, 100)           # 0.46 Brayton at 1100 K

# Helios preconceptual stellarator inputs (Swanson 2026)
HELIOS_P_FUS_REF = F(958)
HELIOS_P_TH_REF = F(1094)
HELIOS_ETA_TH = F(460, 1094)
HELIOS_F_PUMP = F(22, 1094)
HELIOS_M = (HELIOS_P_TH_REF / HELIOS_P_FUS_REF - F(1, 5)) / F(4, 5)
HELIOS_P_OTHER_REF = F(48)


def canonical_digest(payload: Any) -> str:
    """Deterministic SHA-256 hex digest over canonical JSON."""
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _to_fraction(val: int | str | F) -> F:
    if isinstance(val, F):
        return val
    if isinstance(val, int):
        return F(val)
    if isinstance(val, str):
        return F(val)
    raise TypeError(f"Tier-0 exact kernel requires int, str, or Fraction (got {type(val).__name__})")


# ---- Hyperedge 1: Core D-T Alpha Heating Fraction & Knife-Edge ----
def alpha_heating_fraction(q_sci: F) -> F:
    """Exact 0-D D-T alpha-heating fraction f = Q_sci / (Q_sci + 5)."""
    q = _to_fraction(q_sci)
    if q <= 0:
        raise ValueError("Q_sci must be strictly positive")
    return q / (q + F(5))


def knife_edge_sensitivity(q_sci: F) -> F:
    """Exact fixed-point sensitivity d(ln Q)/d(ln x) = (Q + 5) / 5."""
    q = _to_fraction(q_sci)
    if q <= 0:
        raise ValueError("Q_sci must be strictly positive")
    return (q + F(5)) / F(5)


def confinement_perturbation_q(q_sci: F, delta_x: F) -> Dict[str, Any]:
    """Exact fixed-point Q after relative confinement perturbation delta_x.

    Returns status='IGNITED' (q_new=None) when (1 + delta_x) * f >= 1.
    """
    q0 = _to_fraction(q_sci)
    dx = _to_fraction(delta_x)
    f0 = alpha_heating_fraction(q0)
    f_new = (F(1) + dx) * f0
    if f_new <= 0:
        return {"status": "EXTINGUISHED", "q_new": F(0), "f_new": f_new}
    if f_new >= 1:
        return {"status": "IGNITED", "q_new": None, "f_new": f_new}
    q_new = F(5) * f_new / (F(1) - f_new)
    return {"status": "HEATED_STEADY_STATE", "q_new": q_new, "f_new": f_new}


def control_precision_df(q_sci: F, rel_dq: F) -> F:
    """Exact F-01a control-precision band df = (dQ/Q) * f * (1 - f)."""
    q = _to_fraction(q_sci)
    rdq = _to_fraction(rel_dq)
    f = alpha_heating_fraction(q)
    return rdq * f * (F(1) - f)


# ---- Hyperedge 2: Fast-Alpha Loss & Helium Ash & Tritium Burn ----
def fast_alpha_loss_q(q0: F, f_alpha_loss: F) -> F:
    """Exact fixed-state fast-alpha loss: Q_new = 5 / (5/Q_0 + f_loss)."""
    q = _to_fraction(q0)
    fl = _to_fraction(f_alpha_loss)
    if q <= 0 or fl < 0 or fl >= 1:
        raise ValueError("Require Q_0 > 0 and 0 <= f_alpha_loss < 1")
    return F(5) / (F(5) / q + fl)


def helium_ash_ignition_factor(f_he: F) -> F:
    """Exact F-12 helium-ash confinement multiplier: (1 - f/2) / (1 - 2f)^2."""
    f = _to_fraction(f_he)
    if f < 0 or f >= F(1, 2):
        raise ValueError("Helium ash fraction must satisfy 0 <= f_he < 0.5")
    denom = (F(1) - F(2) * f) ** 2
    return (F(1) - f / F(2)) / denom


def effective_tritium_burn_fraction(f_b: F, puff_ratio_k: F) -> F:
    """Exact effective burn fraction under tritium puffing: f_b_eff = f_b / (1 + k)."""
    fb = _to_fraction(f_b)
    k = _to_fraction(puff_ratio_k)
    if not (0 < fb <= 1) or k < 0:
        raise ValueError("Require 0 < f_b <= 1 and k >= 0")
    return fb / (F(1) + k)


# ---- Hyperedge 3: Plant Power Balance (Q_eng, Q_wall, Unconditional Ceilings) ----
@dataclass(frozen=True)
class PlantLedgerConfig:
    name: str
    m_blanket: F
    eta_th: F
    eta_h: F
    f_pump: F
    f_other_mw: F
    evidence_label: str  # VERIFIED | PLAUSIBLE | SPECULATIVE | UNKNOWN
    tier: str            # PROVED | CONDITIONAL | OPEN | SEMANTICALLY UNVERIFIED


def plant_power_balance(p_fus_mw: F, q_sci: F, cfg: PlantLedgerConfig) -> Dict[str, Any]:
    """Exact 0-D plant power balance separating Q_sci, Q_eng, and Q_wall."""
    pf = _to_fraction(p_fus_mw)
    q = _to_fraction(q_sci)
    if pf <= 0 or q <= 0:
        raise ValueError("P_fus and Q_sci must be strictly positive")
    if cfg.f_pump < 0 or cfg.eta_th <= 0 or cfg.eta_h <= 0:
        raise ValueError("Invalid plant efficiency/pumping parameters")

    p_aux = pf / q
    p_th = cfg.m_blanket * F(4, 5) * pf + F(1, 5) * pf + p_aux
    p_gross = cfg.eta_th * p_th
    p_pump = cfg.f_pump * p_th
    p_recirc = p_aux / cfg.eta_h + p_pump + cfg.f_other_mw
    p_net = p_gross - p_recirc
    q_eng = p_gross / p_recirc if p_recirc > 0 else None
    q_wall = pf / p_recirc if p_recirc > 0 else None

    # Unconditional pumping ceilings (F-09, F-10)
    q_eng_ceiling = (cfg.eta_th / cfg.f_pump) if cfg.f_pump > 0 else None
    q_wall_ceiling = (
        F(1) / (cfg.f_pump * (F(4, 5) * cfg.m_blanket + F(1, 5)))
        if cfg.f_pump > 0
        else None
    )

    return {
        "config": cfg.name,
        "p_fus_mw": pf,
        "p_aux_mw": p_aux,
        "p_th_mw": p_th,
        "p_gross_mw": p_gross,
        "p_pump_mw": p_pump,
        "p_recirc_mw": p_recirc,
        "p_net_mw": p_net,
        "q_sci": q,
        "q_eng": q_eng,
        "q_wall": q_wall,
        "q_eng_ceiling": q_eng_ceiling,
        "q_wall_ceiling": q_wall_ceiling,
        "evidence_label": cfg.evidence_label,
        "tier": cfg.tier,
    }


def min_q_sci_for_target_q_eng(target_q_eng: F, m_blanket: F, eta_th: F, eta_h: F) -> Tuple[F, F]:
    """Unconditional lower bounds for achieving target Q_eng (even with F_other = 0):
      1. f_pump < eta_th / target_q_eng
      2. Q_sci >= (target_q_eng / (eta_th * eta_h) - 1) / (4*M/5 + 1/5)
    """
    tq = _to_fraction(target_q_eng)
    f_pump_sup = eta_th / tq
    thermal_mult = F(4, 5) * m_blanket + F(1, 5)
    q_sci_min = (tq / (eta_th * eta_h) - F(1)) / thermal_mult
    return f_pump_sup, q_sci_min


# ---- Hyperedge 4: Network / Fleet Mediant Bound (F-08) ----
def fleet_aggregate_q(nodes: Sequence[Tuple[F, F]]) -> Dict[str, Any]:
    """Exact mediant bound for a fleet of (P_fus_i, P_heat_i) fusion pixels."""
    if not nodes:
        raise ValueError("Fleet must contain at least one node")
    p_fus_sum = F(0)
    p_heat_sum = F(0)
    node_qs: List[F] = []
    for pf, ph in nodes:
        pf_f = _to_fraction(pf)
        ph_f = _to_fraction(ph)
        if pf_f < 0 or ph_f <= 0:
            raise ValueError("Each node needs P_fus >= 0 and P_heat > 0")
        p_fus_sum += pf_f
        p_heat_sum += ph_f
        node_qs.append(pf_f / ph_f)
    q_fleet = p_fus_sum / p_heat_sum
    q_min = min(node_qs)
    q_max = max(node_qs)
    has_weaker = any(q < q_max for q in node_qs)
    return {
        "q_fleet": q_fleet,
        "q_min": q_min,
        "q_max": q_max,
        "within_mediant_bounds": q_min <= q_fleet <= q_max,
        "strictly_below_best_when_heterogeneous": (not has_weaker) or (q_fleet < q_max),
    }


# ---- Fusion Pixel Container (Single-Writer + Rollback + Null-Not-Zero) ----
def make_fusion_pixel(
    pixel_id: str,
    concept_family: str,
    p_fus_mw: F,
    q_sci: F,
    plant_cfg: PlantLedgerConfig,
    *,
    major_radius_m: Optional[F] = None,
    divertor_model_present: bool = False,
    tritium_model_present: bool = False,
    neutronics_model_present: bool = False,
) -> Dict[str, Any]:
    """Build a canonical Fusion Pixel node bundle with explicit null-not-zero channels."""
    f_alpha = alpha_heating_fraction(q_sci)
    plant = plant_power_balance(p_fus_mw, q_sci, plant_cfg)

    channels: Dict[str, Any] = {
        "core_plasma": {
            "writer": "tier0_exact_kernel",
            "imas_ids": "summary.global_quantities",
            "p_fus_mw": str(plant["p_fus_mw"]),
            "p_aux_mw": str(plant["p_aux_mw"]),
            "q_sci": str(plant["q_sci"]),
            "alpha_heating_fraction": str(f_alpha),
            "knife_edge_sensitivity": str(knife_edge_sensitivity(q_sci)),
            "evidence_label": "VERIFIED",
            "tier": "PROVED",
        },
        "equilibrium_magnets": {
            "writer": "tier0_geometry_stub" if major_radius_m is not None else None,
            "imas_ids": "equilibrium.time_slice.global_quantities",
            "major_radius_m": str(_to_fraction(major_radius_m)) if major_radius_m is not None else None,
        },
        "edge_divertor": {
            "writer": "absent" if not divertor_model_present else "external_adapter",
            "imas_ids": "edge_profiles",
            "q_peak_mw_m2": None,  # Absent model = None, NEVER 0
        },
        "fast_particles": {
            "writer": "tier0_exact_kernel",
            "imas_ids": "distributions",
            "f_alpha_loss": "0",
        },
        "blanket_neutronics": {
            "writer": "absent" if not neutronics_model_present else "external_adapter",
            "imas_ids": "neutron_diagnostic",
            "tbr": None,  # Absent model = None, NEVER 0
            "m_blanket_assumed": str(plant_cfg.m_blanket),
        },
        "tritium_cycle": {
            "writer": "absent" if not tritium_model_present else "external_adapter",
            "imas_ids": "gas_injection",
            "startup_inventory_kg": None,  # Absent model = None, NEVER 0
        },
        "plant_power_balance": {
            "writer": "tier0_exact_kernel",
            "imas_ids": "plant_power_balance_extension",
            "config": plant["config"],
            "p_th_mw": str(plant["p_th_mw"]),
            "p_gross_mw": str(plant["p_gross_mw"]),
            "p_recirc_mw": str(plant["p_recirc_mw"]),
            "p_net_mw": str(plant["p_net_mw"]),
            "q_eng": str(plant["q_eng"]) if plant["q_eng"] is not None else None,
            "q_wall": str(plant["q_wall"]) if plant["q_wall"] is not None else None,
            "q_eng_ceiling": str(plant["q_eng_ceiling"]) if plant["q_eng_ceiling"] is not None else None,
            "q_wall_ceiling": str(plant["q_wall_ceiling"]) if plant["q_wall_ceiling"] is not None else None,
            "evidence_label": plant["evidence_label"],
            "tier": plant["tier"],
        },
        "voidcity_export_envelope": {
            "writer": "tier0_exact_kernel",
            "scenario_only": True,
            "ai_energy_gain_credit": "0",
            "p_net_mw": str(plant["p_net_mw"]),
            "q_sci": str(plant["q_sci"]),
            "q_eng": str(plant["q_eng"]) if plant["q_eng"] is not None else None,
            "q_wall": str(plant["q_wall"]) if plant["q_wall"] is not None else None,
            "validity_domain": "0-D fixed-point steady state; no 2-D/3-D transport or exhaust solved",
        },
    }

    pixel = {
        "schema": "voidcity-fusion-pixel/0.1",
        "pixel_id": pixel_id,
        "concept_family": concept_family,
        "channels": channels,
    }
    pixel["receipt_sha256"] = canonical_digest(pixel)
    return pixel


def apply_writer_update(
    pixel: Dict[str, Any],
    channel: str,
    writer: str,
    updates: Dict[str, Any],
) -> Tuple[str, Dict[str, Any]]:
    """Transactional single-writer update: rejects & returns untouched copy on violation."""
    snapshot = deepcopy(pixel)
    if channel not in snapshot["channels"]:
        return "REJECTED_UNKNOWN_CHANNEL", pixel
    current_writer = snapshot["channels"][channel].get("writer")
    if current_writer is not None and current_writer != writer:
        return "REJECTED_WRITER_CONFLICT", pixel
    for k, v in updates.items():
        if k == "ai_energy_gain_credit" and str(v) != "0":
            return "REJECTED_AI_ENERGY_CREDIT", pixel
        snapshot["channels"][channel][k] = v
    snapshot["channels"][channel]["writer"] = writer
    snapshot.pop("receipt_sha256", None)
    snapshot["receipt_sha256"] = canonical_digest(snapshot)
    return "COMMITTED", snapshot


# ---- Pre-defined standing DBE plant configurations (675 MW design point) ----
STANDING_CONFIGS: Dict[str, PlantLedgerConfig] = {
    "eu_demo_fixed": PlantLedgerConfig(
        name="EU-DEMO-like, fixed loads",
        m_blanket=KEMBLETON_M,
        eta_th=KEMBLETON_ETA_TH,
        eta_h=KEMBLETON_ETA_H,
        f_pump=KEMBLETON_F_PUMP,
        f_other_mw=EU_DEMO_F_OTHER,
        evidence_label="VERIFIED",
        tier="CONDITIONAL",
    ),
    "eu_demo_scaled": PlantLedgerConfig(
        name="EU-DEMO-like, scaled loads",
        m_blanket=KEMBLETON_M,
        eta_th=KEMBLETON_ETA_TH,
        eta_h=KEMBLETON_ETA_H,
        f_pump=KEMBLETON_F_PUMP,
        f_other_mw=EU_DEMO_F_OTHER * F(675, 2000),
        evidence_label="VERIFIED",
        tier="CONDITIONAL",
    ),
    "he_pump_ceiling": PlantLedgerConfig(
        name="He-pump ceiling (F=0)",
        m_blanket=ARC_M,
        eta_th=ARC_ETA_TH,
        eta_h=KEMBLETON_ETA_H,
        f_pump=KEMBLETON_F_PUMP,
        f_other_mw=F(0),
        evidence_label="VERIFIED",
        tier="PROVED",
    ),
    "helios_fixed": PlantLedgerConfig(
        name="Helios-like, fixed loads (preconceptual)",
        m_blanket=HELIOS_M,
        eta_th=HELIOS_ETA_TH,
        eta_h=KEMBLETON_ETA_H,
        f_pump=HELIOS_F_PUMP,
        f_other_mw=HELIOS_P_OTHER_REF,
        evidence_label="PLAUSIBLE",
        tier="CONDITIONAL",
    ),
    "helios_scaled": PlantLedgerConfig(
        name="Helios-like, scaled loads (preconceptual)",
        m_blanket=HELIOS_M,
        eta_th=HELIOS_ETA_TH,
        eta_h=KEMBLETON_ETA_H,
        f_pump=HELIOS_F_PUMP,
        f_other_mw=HELIOS_P_OTHER_REF * F(675, 958),
        evidence_label="PLAUSIBLE",
        tier="CONDITIONAL",
    ),
}


if __name__ == "__main__":
    summary = {}
    for key, cfg in STANDING_CONFIGS.items():
        r = plant_power_balance(F(675), F(1000), cfg)
        summary[key] = {
            "config": cfg.name,
            "Q_sci": float(r["q_sci"]),
            "Q_eng": round(float(r["q_eng"]), 4),
            "Q_wall": round(float(r["q_wall"]), 4),
            "P_net_MW": round(float(r["p_net_mw"]), 2),
            "Q_eng_ceiling": round(float(r["q_eng_ceiling"]), 4),
        }
    print(json.dumps(summary, indent=2))
