"""Propagate pixel discrepancy through hyperedges into composite gains.

Two bounds are reported:
  * Monte Carlo ensemble over independent pixel deltas
  * Interval-arithmetic enclosure of the same couplings

Every declared nonzero plant-parameter discrepancy that sensitivity analysis
perturbs is carried into the Q_sci, Q_eng, and Q_wall bounds. Exact Fraction
standing numbers are never replaced by these floats.
"""

from __future__ import annotations

import itertools
import random
from typing import Any, Dict, Iterable, List, Optional, Tuple

from fusion_build.kernel import STANDING_CONFIGS, PlantLedgerConfig, plant_power_balance
from fusion_build.rational import to_fraction

# Parameters whose residual deltas enter the Tier-0 plant hyperedge.
# Matches the factors used by sensitivity analysis.
PROPAGATED_PARAMETERS = (
    "q_sci",
    "p_fus_mw",
    "eta_h",
    "m_blanket",
    "eta_th",
    "f_pump",
)


def _half_width(discrepancy: Dict[str, Any], quantity: str) -> float:
    item = (discrepancy.get("quantities") or {}).get(quantity) or {}
    delta = item.get("delta") or {}
    half = delta.get("half_width")
    if half is None:
        return 0.0
    return abs(float(half))


def declared_half_widths(discrepancy: Dict[str, Any]) -> Dict[str, float]:
    return {name: _half_width(discrepancy, name) for name in PROPAGATED_PARAMETERS}


def _perturbed_config(
    cfg: PlantLedgerConfig,
    *,
    eta_h: float,
    m_blanket: float,
    eta_th: float,
    f_pump: float,
) -> PlantLedgerConfig:
    return PlantLedgerConfig(
        name=cfg.name,
        m_blanket=to_fraction(str(max(m_blanket, 1e-9))),
        eta_th=to_fraction(str(max(eta_th, 1e-9))),
        eta_h=to_fraction(str(max(eta_h, 1e-9))),
        f_pump=to_fraction(str(max(f_pump, 0.0))),
        f_other_mw=cfg.f_other_mw,
        evidence_label=cfg.evidence_label,
        tier=cfg.tier,
    )


def _evaluate(
    *,
    p_fus_mw: float,
    q_sci: float,
    cfg: PlantLedgerConfig,
    eta_h: float,
    m_blanket: float,
    eta_th: float,
    f_pump: float,
) -> Dict[str, Optional[float]]:
    plant = plant_power_balance(
        to_fraction(str(max(p_fus_mw, 1e-9))),
        to_fraction(str(max(q_sci, 1e-9))),
        _perturbed_config(cfg, eta_h=eta_h, m_blanket=m_blanket, eta_th=eta_th, f_pump=f_pump),
    )
    return {
        "q_sci": float(plant["q_sci"]),
        "q_eng": None if plant["q_eng"] is None else float(plant["q_eng"]),
        "q_wall": None if plant["q_wall"] is None else float(plant["q_wall"]),
    }


def _point_parameters(cfg: PlantLedgerConfig, *, p_fus_mw: float, q_sci: float) -> Dict[str, float]:
    return {
        "q_sci": q_sci,
        "p_fus_mw": p_fus_mw,
        "eta_h": float(cfg.eta_h),
        "m_blanket": float(cfg.m_blanket),
        "eta_th": float(cfg.eta_th),
        "f_pump": float(cfg.f_pump),
    }


def _band_edges(point: float, half: float, *, floor: Optional[float] = None) -> Tuple[float, float]:
    lo = point - half
    hi = point + half
    if floor is not None:
        lo = max(lo, floor)
        hi = max(hi, floor)
    return lo, hi


def interval_propagate_plant(
    *,
    p_fus_mw: float,
    q_sci: float,
    plant_config: str,
    half_widths: Optional[Dict[str, float]] = None,
    q_sci_half: Optional[float] = None,
    p_fus_half: float = 0.0,
) -> Dict[str, Any]:
    """Interval enclosure of Q_sci, Q_eng, Q_wall under independent residual bands."""
    cfg = STANDING_CONFIGS[plant_config]
    widths = dict(half_widths or {})
    if q_sci_half is not None:
        widths["q_sci"] = q_sci_half
    widths.setdefault("p_fus_mw", p_fus_half)
    point = _point_parameters(cfg, p_fus_mw=p_fus_mw, q_sci=q_sci)

    axes: Dict[str, Tuple[float, float]] = {}
    for name in PROPAGATED_PARAMETERS:
        floor = 1e-9 if name != "f_pump" else 0.0
        axes[name] = _band_edges(point[name], float(widths.get(name, 0.0)), floor=floor)

    q_sci_vals: List[float] = []
    q_eng_vals: List[float] = []
    q_wall_vals: List[float] = []
    corners: Iterable[Tuple[float, ...]] = itertools.product(
        *(axes[name] for name in PROPAGATED_PARAMETERS)
    )
    for combo in corners:
        sample = dict(zip(PROPAGATED_PARAMETERS, combo))
        evaluated = _evaluate(
            p_fus_mw=sample["p_fus_mw"],
            q_sci=sample["q_sci"],
            cfg=cfg,
            eta_h=sample["eta_h"],
            m_blanket=sample["m_blanket"],
            eta_th=sample["eta_th"],
            f_pump=sample["f_pump"],
        )
        q_sci_vals.append(evaluated["q_sci"])
        if evaluated["q_eng"] is not None:
            q_eng_vals.append(evaluated["q_eng"])
        if evaluated["q_wall"] is not None:
            q_wall_vals.append(evaluated["q_wall"])

    return {
        "method": "interval_arithmetic",
        "parameters": list(PROPAGATED_PARAMETERS),
        "half_widths": {name: float(widths.get(name, 0.0)) for name in PROPAGATED_PARAMETERS},
        "q_sci": {"low": min(q_sci_vals), "high": max(q_sci_vals)},
        "q_eng": {
            "low": min(q_eng_vals) if q_eng_vals else None,
            "high": max(q_eng_vals) if q_eng_vals else None,
        },
        "q_wall": {
            "low": min(q_wall_vals) if q_wall_vals else None,
            "high": max(q_wall_vals) if q_wall_vals else None,
        },
        "notes": (
            "Enclosure of the Tier-0 plant hyperedge over every declared "
            "nonzero parameter delta. Point values stay exact Fractions."
        ),
    }


def monte_carlo_propagate(
    *,
    p_fus_mw: float,
    q_sci: float,
    plant_config: str,
    half_widths: Optional[Dict[str, float]] = None,
    q_sci_half: Optional[float] = None,
    n: int = 256,
    seed: int = 1000,
) -> Dict[str, Any]:
    rng = random.Random(seed)
    cfg = STANDING_CONFIGS[plant_config]
    widths = dict(half_widths or {})
    if q_sci_half is not None:
        widths["q_sci"] = q_sci_half
    point = _point_parameters(cfg, p_fus_mw=p_fus_mw, q_sci=q_sci)

    q_sci_samples: List[float] = []
    q_eng_samples: List[float] = []
    q_wall_samples: List[float] = []
    for _ in range(n):
        sample = {}
        for name in PROPAGATED_PARAMETERS:
            half = float(widths.get(name, 0.0))
            draw = point[name] + (0.0 if half == 0.0 else rng.uniform(-half, half))
            if name == "f_pump":
                draw = max(draw, 0.0)
            else:
                draw = max(draw, 1e-9)
            sample[name] = draw
        evaluated = _evaluate(
            p_fus_mw=sample["p_fus_mw"],
            q_sci=sample["q_sci"],
            cfg=cfg,
            eta_h=sample["eta_h"],
            m_blanket=sample["m_blanket"],
            eta_th=sample["eta_th"],
            f_pump=sample["f_pump"],
        )
        q_sci_samples.append(evaluated["q_sci"])
        if evaluated["q_eng"] is not None:
            q_eng_samples.append(evaluated["q_eng"])
        if evaluated["q_wall"] is not None:
            q_wall_samples.append(evaluated["q_wall"])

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
        "parameters": list(PROPAGATED_PARAMETERS),
        "half_widths": {name: float(widths.get(name, 0.0)) for name in PROPAGATED_PARAMETERS},
        "q_sci": _summary(q_sci_samples),
        "q_eng": _summary(q_eng_samples),
        "q_wall": _summary(q_wall_samples),
        "notes": (
            "Ensemble samples every declared parameter residual. "
            "Standing Fraction values are unchanged."
        ),
    }


def propagate_composite_uncertainty(
    *,
    family: str,
    outputs: Dict[str, Any],
    discrepancy: Dict[str, Any],
    plant_config: str = "eu_demo_fixed",
    n: int = 256,
    seed: int = 1000,
    half_widths: Optional[Dict[str, float]] = None,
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
    widths = declared_half_widths(discrepancy)
    if half_widths:
        widths.update(half_widths)
    interval = interval_propagate_plant(
        p_fus_mw=p_fus,
        q_sci=q_sci,
        plant_config=plant_config,
        half_widths=widths,
    )
    mc = monte_carlo_propagate(
        p_fus_mw=p_fus,
        q_sci=q_sci,
        plant_config=plant_config,
        half_widths=widths,
        n=n,
        seed=seed,
    )
    return {
        "status": "UNVALIDATED",
        "monte_carlo": mc,
        "interval": interval,
        "propagated_parameters": list(PROPAGATED_PARAMETERS),
        "notes": (
            "Uncertainty is propagated through the plant hyperedge using every "
            "declared pixel discrepancy. Q_sci, Q_eng, and Q_wall bands are "
            "reported separately."
        ),
    }
