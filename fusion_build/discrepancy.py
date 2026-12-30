"""Kennedy-O'Hagan model-discrepancy layer.

Every reduced-model pixel output is a point value plus a discrepancy term
delta with provenance. Exact Tier-0 standing numbers stay on the Fraction
path. Delta is always stored as an additive residual band around the point
value: y_obs ≈ y_model + delta. Absolute output bounds are derived
separately as [value + delta.low, value + delta.high].

Kennedy-O'Hagan:
    y_obs(x) = rho * y_model(x) + delta(x) + epsilon

Where evidence is thin, delta stays wide and the result is flagged
UNVALIDATED. Real calibrations are TODO entries with a named source.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from fusion_build.calibration import (
    default_evidence_source,
    todos_for_family,
)
from fusion_build.rational import frac_str

# Conservative uncalibrated prior half-widths. These are declared priors,
# not fitted residuals and not measurements.
PRIOR_HALF_WIDTH = {
    "q_sci": 500.0,          # wide: 0-D Q is a knife-edge near ignition
    "q_eng": 2.0,
    "q_wall": 4.0,
    "p_fus_mw": 0.0,         # specified operating-point input
    "p_aux_mw": 0.05,        # relative later; absolute fallback
    "p_th_mw": 50.0,
    "p_gross_mw": 20.0,
    "p_pump_mw": 10.0,
    "p_recirc_mw": 20.0,
    "p_net_mw": 30.0,
    "alpha_heating_fraction": 0.0,  # exact identity given Q_sci
    "knife_edge_sensitivity": 0.0,
    "eta_h": 0.05,
    "eta_th": 0.05,
    "f_pump": 0.02,
    "m_blanket": 0.08,
    "control_precision_df": 0.0,
}

EXACT_IDENTITIES = frozenset(
    {
        "alpha_heating_fraction",
        "knife_edge_sensitivity",
        "control_precision_df",
    }
)

SPECIFIED_INPUTS = frozenset({"p_fus_mw", "q_sci"})


@dataclass(frozen=True)
class Discrepancy:
    quantity: str
    pixel: str
    value: Optional[str]
    unit: str
    delta_low: Optional[float]
    delta_high: Optional[float]
    delta_half_width: Optional[float]
    evidence_source: Dict[str, Any]
    calibration_status: str
    sensitivity_rank: Optional[int]
    method: str
    notes: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "quantity": self.quantity,
            "pixel": self.pixel,
            "value": self.value,
            "unit": self.unit,
            "delta": {
                "low": self.delta_low,
                "high": self.delta_high,
                "half_width": self.delta_half_width,
                "coordinates": "additive_residual",
            },
            "bounds": absolute_bounds(self.value, self.delta_low, self.delta_high),
            "evidence_source": dict(self.evidence_source),
            "calibration_status": self.calibration_status,
            "sensitivity_rank": self.sensitivity_rank,
            "method": self.method,
            "notes": self.notes,
        }


def absolute_bounds(
    value: Any,
    delta_low: Optional[float],
    delta_high: Optional[float],
) -> Dict[str, Optional[float]]:
    """Convert an additive residual band into absolute output bounds."""
    numeric = _as_float(value)
    if numeric is None or delta_low is None or delta_high is None:
        return {"low": None, "high": None}
    return {"low": numeric + float(delta_low), "high": numeric + float(delta_high)}


def residual_band(half_width: Optional[float]) -> Dict[str, Optional[float]]:
    if half_width is None:
        return {"low": None, "high": None, "half_width": None}
    half = abs(float(half_width))
    return {"low": -half, "high": half, "half_width": half}


def _as_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, Fraction):
        return float(value)
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        return float(Fraction(value))
    return None


def kennedy_ohagan_delta(
    model_values: Sequence[float],
    observed_values: Sequence[float],
    *,
    rho: float = 1.0,
) -> Dict[str, Any]:
    """Estimate additive discrepancy from paired model / observation values.

    Callers must pass real or clearly labelled synthetic pairs. This function
    never loads a dataset.
    """
    if len(model_values) != len(observed_values):
        raise ValueError("Kennedy-O'Hagan pairs must have equal length")
    if not model_values:
        raise ValueError("Kennedy-O'Hagan needs at least one pair")
    residuals = [obs - rho * model for model, obs in zip(model_values, observed_values)]
    n = len(residuals)
    mean = sum(residuals) / n
    if n == 1:
        std = abs(residuals[0])
    else:
        var = sum((r - mean) ** 2 for r in residuals) / (n - 1)
        std = var ** 0.5
    half = max(abs(mean) + 2.0 * std, std)
    return {
        "method": "kennedy_ohagan_additive",
        "rho": rho,
        "n": n,
        "mean": mean,
        "std": std,
        "delta_low": mean - half,
        "delta_high": mean + half,
        "delta_half_width": half,
        "residuals": residuals,
    }


def prior_half_width(quantity: str, value: Optional[float]) -> Optional[float]:
    if quantity in EXACT_IDENTITIES:
        return 0.0
    if quantity == "p_fus_mw":
        return 0.0
    declared = PRIOR_HALF_WIDTH.get(quantity)
    if declared is None:
        if value is None:
            return None
        return max(abs(value), 1.0)
    if quantity == "p_aux_mw" and value is not None:
        return max(abs(value) * 0.25, declared)
    return declared


def discrepancy_for_output(
    *,
    family: str,
    pixel: str,
    quantity: str,
    value: Any,
    unit: str,
    sensitivity_rank: Optional[int] = None,
    fitted: Optional[Dict[str, Any]] = None,
) -> Discrepancy:
    point = None if value is None else (value if isinstance(value, str) else frac_str(value) if isinstance(value, Fraction) else str(value))
    numeric = _as_float(value)

    if quantity in EXACT_IDENTITIES and value is not None:
        return Discrepancy(
            quantity=quantity,
            pixel=pixel,
            value=point,
            unit=unit,
            delta_low=0.0,
            delta_high=0.0,
            delta_half_width=0.0,
            evidence_source={
                "kind": "exact_identity",
                "name": "tier0_exact_kernel",
                "source_id": "KERNEL-TIER0-EXACT",
                "citation": "Exact rational identity of the Tier-0 kernel",
                "url": None,
                "vendored": False,
                "status": "EXACT_IDENTITY",
            },
            calibration_status="EXACT_IDENTITY",
            sensitivity_rank=sensitivity_rank,
            method="exact_identity",
            notes="Algebraic identity. Delta is identically zero on the Fraction path.",
        )

    if value is None:
        source = default_evidence_source(family, pixel, quantity)
        return Discrepancy(
            quantity=quantity,
            pixel=pixel,
            value=None,
            unit=unit,
            delta_low=None,
            delta_high=None,
            delta_half_width=None,
            evidence_source=source,
            calibration_status="UNVALIDATED",
            sensitivity_rank=sensitivity_rank,
            method="null_not_zero",
            notes="Unmodeled quantity stays null. Delta is unknown, never zero.",
        )

    if fitted is not None:
        status = fitted.get("calibration_status", "SYNTHETIC_TEST_ONLY")
        return Discrepancy(
            quantity=quantity,
            pixel=pixel,
            value=point,
            unit=unit,
            delta_low=fitted["delta_low"],
            delta_high=fitted["delta_high"],
            delta_half_width=fitted["delta_half_width"],
            evidence_source=fitted.get("evidence_source") or default_evidence_source(family, pixel, quantity),
            calibration_status=status,
            sensitivity_rank=sensitivity_rank,
            method=fitted.get("method", "kennedy_ohagan_additive"),
            notes=fitted.get("notes", "Fitted discrepancy from labelled pairs."),
        )

    half = prior_half_width(quantity, numeric)
    source = default_evidence_source(family, pixel, quantity)
    # Specified Q_sci is an operating-point input; the reduced model is still
    # uncalibrated against shots, so the band stays wide.
    if quantity == "q_sci" and half is None:
        half = PRIOR_HALF_WIDTH["q_sci"]
    notes = (
        "Uncalibrated prior. Real calibration is a TODO against the named source. "
        "No shot or high-fidelity residual has been ingested."
    )
    if quantity in SPECIFIED_INPUTS and quantity != "q_sci":
        notes = "Specified operating-point input. Delta is identically zero."
        half = 0.0
        status = "EXACT_IDENTITY"
    else:
        status = "UNVALIDATED"
    return Discrepancy(
        quantity=quantity,
        pixel=pixel,
        value=point,
        unit=unit,
        delta_low=None if half is None else -abs(half),
        delta_high=None if half is None else abs(half),
        delta_half_width=half,
        evidence_source=source,
        calibration_status=status,
        sensitivity_rank=sensitivity_rank,
        method="uncalibrated_prior",
        notes=notes,
    )


PIXEL_FOR_OUTPUT = {
    "p_fus_mw": "core_plasma",
    "q_sci": "core_plasma",
    "alpha_heating_fraction": "core_plasma",
    "p_aux_mw": "heating",
    "p_th_mw": "balance_of_plant",
    "p_gross_mw": "balance_of_plant",
    "p_pump_mw": "balance_of_plant",
    "p_recirc_mw": "balance_of_plant",
    "p_net_mw": "balance_of_plant",
    "q_eng": "balance_of_plant",
    "q_wall": "balance_of_plant",
    "q_eng_ceiling": "balance_of_plant",
    "q_wall_ceiling": "balance_of_plant",
    "tbr": "blanket_tritium",
    "startup_inventory_kg": "blanket_tritium",
    "q_peak_mw_m2": "exhaust_divertor",
    "capital_usd": "balance_of_plant",
    "m_blanket": "blanket_tritium",
    "eta_h": "heating",
    "eta_th": "balance_of_plant",
    "f_pump": "balance_of_plant",
    "control_precision_df": "controls",
}


def attach_discrepancy_block(
    *,
    family: str,
    outputs: Dict[str, Any],
    ranks: Optional[Dict[str, int]] = None,
) -> Dict[str, Any]:
    ranks = ranks or {}
    quantities: Dict[str, Any] = {}
    for name, item in outputs.items():
        if name == "ai_energy_gain_credit":
            continue
        pixel = PIXEL_FOR_OUTPUT.get(name, "core_plasma")
        disc = discrepancy_for_output(
            family=family,
            pixel=pixel,
            quantity=name,
            value=item.get("value") if isinstance(item, dict) else item,
            unit=(item.get("unit") if isinstance(item, dict) else "1"),
            sensitivity_rank=ranks.get(name),
        )
        quantities[name] = disc.to_dict()

    gains = {}
    for gain in ("q_sci", "q_eng", "q_wall"):
        if gain in quantities:
            gains[gain] = quantities[gain]

    statuses = {q["calibration_status"] for q in quantities.values()}
    if "UNVALIDATED" in statuses or "TODO" in statuses:
        run_status = "UNVALIDATED"
    elif statuses == {"EXACT_IDENTITY"}:
        run_status = "EXACT_IDENTITY"
    else:
        run_status = "UNVALIDATED"

    return {
        "method": "kennedy_ohagan",
        "model": "y_obs = rho * y_model + delta + epsilon",
        "delta_coordinates": "additive_residual",
        "calibration_status": run_status,
        "gains": gains,
        "quantities": quantities,
        "calibration_todos": todos_for_family(family),
        "notes": (
            "Point values remain the exact Tier-0 standing numbers. "
            "delta.low/high are additive residuals around the point value; "
            "bounds.low/high are the derived absolute output interval. "
            "Delta bands are uncalibrated priors until named sources are ingested. "
            "Q_sci, Q_eng, and Q_wall keep separate discrepancy terms."
        ),
    }


def apply_ranks(block: Dict[str, Any], ranks: Dict[str, int]) -> Dict[str, Any]:
    for name, rank in ranks.items():
        if name in block.get("quantities", {}):
            block["quantities"][name]["sensitivity_rank"] = rank
        if name in block.get("gains", {}):
            block["gains"][name]["sensitivity_rank"] = rank
    return block
