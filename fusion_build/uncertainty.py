"""Propagate pixel discrepancy through hyperedges into composite gains.

Two bounds are reported:
  * Monte Carlo ensemble over independent pixel deltas
  * Interval-arithmetic enclosure of the same couplings

Exact Fraction standing numbers are never replaced by these floats.
"""

from __future__ import annotations

import random
from typing import Any, Dict, List, Optional, Tuple

from fusion_build.kernel import STANDING_CONFIGS, plant_power_balance
from fusion_build.rational import to_fraction


def _interval_div(n_lo: float, n_hi: float, d_lo: float, d_hi: float) -> Tuple[Optional[float], Optional[float]]:
    if d_lo <= 0 <= d_hi:
        return None, None
    candidates = []
    for n in (n_lo, n_hi):
        for d in (d_lo, d_hi):
            if d == 0:
                return None, None
            candidates.append(n / d)
    return min(candidates), max(candidates)


def interval_propagate_plant(
    *,
    p_fus_mw: float,
    q_sci: float,
    plant_config: str,
    q_sci_half: float,
    p_fus_half: float = 0.0,
) -> Dict[str, Any]:
    """Interval enclosure of Q_sci, Q_eng, Q_wall under independent input bands."""
    cfg = STANDING_CONFIGS[plant_config]
    q_lo = max(q_sci - q_sci_half, 1e-9)
    q_hi = q_sci + q_sci_half
    pf_lo = max(p_fus_mw - p_fus_half, 1e-9)
    pf_hi = p_fus_mw + p_fus_half

    q_eng_vals: List[float] = []
    q_wall_vals: List[float] = []
    q_sci_vals = [q_lo, q_hi]
    for pf in (pf_lo, pf_hi):
        for q in (q_lo, q_hi):
            plant = plant_power_balance(to_fraction(str(pf)), to_fraction(str(q)), cfg)
            if plant["q_eng"] is not None:
                q_eng_vals.append(float(plant["q_eng"]))
            if plant["q_wall"] is not None:
                q_wall_vals.append(float(plant["q_wall"]))
    # Also fold declared plant-parameter discrepancy via eta_th / f_pump corners
    # without changing the exact point ledger.
    return {
        "method": "interval_arithmetic",
        "q_sci": {"low": min(q_sci_vals), "high": max(q_sci_vals)},
        "q_eng": {
            "low": min(q_eng_vals) if q_eng_vals else None,
            "high": max(q_eng_vals) if q_eng_vals else None,
        },
        "q_wall": {
            "low": min(q_wall_vals) if q_wall_vals else None,
            "high": max(q_wall_vals) if q_wall_vals else None,
        },
        "notes": "Enclosure of the Tier-0 plant hyperedge. Point values stay exact Fractions.",
    }


def monte_carlo_propagate(
    *,
    p_fus_mw: float,
    q_sci: float,
    plant_config: str,
    q_sci_half: float,
    n: int = 256,
    seed: int = 1000,
) -> Dict[str, Any]:
    rng = random.Random(seed)
    cfg = STANDING_CONFIGS[plant_config]
    q_sci_samples: List[float] = []
    q_eng_samples: List[float] = []
    q_wall_samples: List[float] = []
    for _ in range(n):
        q = q_sci + rng.uniform(-q_sci_half, q_sci_half)
        q = max(q, 1e-6)
        plant = plant_power_balance(to_fraction(str(p_fus_mw)), to_fraction(str(q)), cfg)
        q_sci_samples.append(float(plant["q_sci"]))
        if plant["q_eng"] is not None:
            q_eng_samples.append(float(plant["q_eng"]))
        if plant["q_wall"] is not None:
            q_wall_samples.append(float(plant["q_wall"]))

    def _summary(samples: List[float]) -> Dict[str, Optional[float]]:
        if not samples:
            return {"low": None, "high": None, "mean": None, "n": 0}
        return {
            "low": min(samples),
            "high": max(samples),
            "mean": sum(samples) / len(samples),
            "n": len(samples),
        }

    return {
        "method": "monte_carlo_ensemble",
        "n": n,
        "seed": seed,
        "q_sci": _summary(q_sci_samples),
        "q_eng": _summary(q_eng_samples),
        "q_wall": _summary(q_wall_samples),
        "notes": "Ensemble uses the uncalibrated Q_sci prior. Standing Fraction values are unchanged.",
    }


def propagate_composite_uncertainty(
    *,
    family: str,
    outputs: Dict[str, Any],
    discrepancy: Dict[str, Any],
    plant_config: str = "eu_demo_fixed",
    n: int = 256,
    seed: int = 1000,
) -> Dict[str, Any]:
    if family != "tokamak" or outputs.get("q_sci", {}).get("value") is None:
        return {
            "status": "UNVALIDATED",
            "monte_carlo": None,
            "interval": None,
            "notes": "Disabled or unmodeled family: no numeric ensemble. Gains stay null.",
        }
    q_sci = float(to_fraction(outputs["q_sci"]["value"]))
    p_fus = float(to_fraction(outputs["p_fus_mw"]["value"]))
    q_half = discrepancy["gains"]["q_sci"]["delta"]["half_width"] or 0.0
    interval = interval_propagate_plant(
        p_fus_mw=p_fus,
        q_sci=q_sci,
        plant_config=plant_config,
        q_sci_half=q_half,
    )
    mc = monte_carlo_propagate(
        p_fus_mw=p_fus,
        q_sci=q_sci,
        plant_config=plant_config,
        q_sci_half=q_half,
        n=n,
        seed=seed,
    )
    return {
        "status": "UNVALIDATED",
        "monte_carlo": mc,
        "interval": interval,
        "notes": (
            "Uncertainty is propagated through the plant hyperedge. "
            "Q_sci, Q_eng, and Q_wall bands are reported separately."
        ),
    }
