"""Global sensitivity analysis for pixel discrepancy terms.

Morris elementary effects (screening) and a Saltelli-style Sobol estimator
rank which subsystem pixel's delta dominates the composite spread of
Q_sci, Q_eng, and Q_wall. Ranks are computed separately for each gain.
"""

from __future__ import annotations

import random
from typing import Any, Dict, List, Sequence, Tuple

from fusion_build.kernel import STANDING_CONFIGS, plant_power_balance
from fusion_build.pixel import COMPOSITE_CHILDREN
from fusion_build.rational import to_fraction

# Pixel delta half-widths used as GSA factors. Unmodeled pixels still carry a
# wide factor so they can rank highly for quantities they own, even when the
# Tier-0 ledger does not yet couple them into Q_eng.
PIXEL_FACTOR_HALF_WIDTH = {
    "core_plasma": 500.0,       # Q_sci prior
    "heating": 0.05,            # eta_h prior
    "magnets_driver": 1.0,      # unmodeled geometry; no Tier-0 Q coupling
    "blanket_tritium": 0.08,    # m_blanket prior
    "exhaust_divertor": 1.0,    # unmodeled q_peak
    "balance_of_plant": 0.05,   # eta_th / f_pump prior (eta_th uses this width)
    "controls": 0.01,           # relative Q_sci control band
}

# Residual half-widths for plant parameters that enter the ledger.
PARAMETER_HALF_WIDTH = {
    "eta_h": 0.05,
    "m_blanket": 0.08,
    "eta_th": 0.05,
    "f_pump": 0.02,
}


def _evaluate_gains(
    *,
    p_fus_mw: float,
    q_sci: float,
    plant_config: str,
    factors: Dict[str, float],
) -> Dict[str, float]:
    """Map pixel discrepancy factors onto the Tier-0 plant ledger.

    core_plasma shifts Q_sci; heating shifts eta_h; blanket shifts M;
    balance_of_plant shifts eta_th and f_pump; controls shift Q_sci by the
    F-01a-like relative band. Magnets and exhaust do not enter the 0-D ledger,
    so their Tier-0 gain effect is zero — they still dominate their own
    unmodeled outputs.
    """
    cfg = STANDING_CONFIGS[plant_config]
    q = max(q_sci + factors.get("core_plasma", 0.0) + q_sci * factors.get("controls", 0.0), 1e-6)
    eta_h = max(float(cfg.eta_h) + factors.get("heating", 0.0), 1e-6)
    m_blanket = max(float(cfg.m_blanket) + factors.get("blanket_tritium", 0.0), 1e-6)
    eta_th = max(float(cfg.eta_th) + factors.get("balance_of_plant", 0.0), 1e-6)
    # Scale the balance-of-plant factor onto f_pump with the declared pump prior.
    pump_scale = PARAMETER_HALF_WIDTH["f_pump"] / PARAMETER_HALF_WIDTH["eta_th"]
    f_pump = max(float(cfg.f_pump) + factors.get("balance_of_plant", 0.0) * pump_scale, 0.0)

    from fusion_build.kernel import PlantLedgerConfig

    perturbed = PlantLedgerConfig(
        name=cfg.name,
        m_blanket=to_fraction(str(m_blanket)),
        eta_th=to_fraction(str(eta_th)),
        eta_h=to_fraction(str(eta_h)),
        f_pump=to_fraction(str(f_pump)),
        f_other_mw=cfg.f_other_mw,
        evidence_label=cfg.evidence_label,
        tier=cfg.tier,
    )
    plant = plant_power_balance(to_fraction(str(p_fus_mw)), to_fraction(str(q)), perturbed)
    return {
        "q_sci": float(plant["q_sci"]),
        "q_eng": float(plant["q_eng"]) if plant["q_eng"] is not None else 0.0,
        "q_wall": float(plant["q_wall"]) if plant["q_wall"] is not None else 0.0,
    }


def morris_ranks(
    *,
    p_fus_mw: float,
    q_sci: float,
    plant_config: str,
    trajectories: int = 8,
    seed: int = 1000,
) -> Dict[str, Any]:
    rng = random.Random(seed)
    names = list(COMPOSITE_CHILDREN)
    effects: Dict[str, Dict[str, List[float]]] = {
        gain: {name: [] for name in names} for gain in ("q_sci", "q_eng", "q_wall")
    }
    for _ in range(trajectories):
        base = {name: rng.uniform(-1.0, 1.0) * PIXEL_FACTOR_HALF_WIDTH[name] * 0.0 for name in names}
        # Start at the origin (zero discrepancy) so effects measure delta.
        current = dict(base)
        y0 = _evaluate_gains(p_fus_mw=p_fus_mw, q_sci=q_sci, plant_config=plant_config, factors=current)
        order = names[:]
        rng.shuffle(order)
        for name in order:
            step = PIXEL_FACTOR_HALF_WIDTH[name]
            current[name] = current[name] + step
            y1 = _evaluate_gains(p_fus_mw=p_fus_mw, q_sci=q_sci, plant_config=plant_config, factors=current)
            for gain in effects:
                denom = step if step != 0 else 1.0
                effects[gain][name].append(abs(y1[gain] - y0[gain]) / denom)
            y0 = y1

    mu_star: Dict[str, Dict[str, float]] = {}
    ranks: Dict[str, Dict[str, int]] = {}
    for gain, per_pixel in effects.items():
        mu_star[gain] = {
            name: (sum(vals) / len(vals) if vals else 0.0) for name, vals in per_pixel.items()
        }
        ordered = sorted(names, key=lambda n: mu_star[gain][n], reverse=True)
        ranks[gain] = {name: i + 1 for i, name in enumerate(ordered)}
    return {
        "method": "morris",
        "trajectories": trajectories,
        "seed": seed,
        "mu_star": mu_star,
        "ranks": ranks,
    }


def sobol_ranks(
    *,
    p_fus_mw: float,
    q_sci: float,
    plant_config: str,
    n: int = 64,
    seed: int = 1000,
) -> Dict[str, Any]:
    """Saltelli first-order Sobol estimator with independent uniform factors."""
    rng = random.Random(seed)
    names = list(COMPOSITE_CHILDREN)
    k = len(names)

    def sample_matrix() -> List[Dict[str, float]]:
        rows = []
        for _ in range(n):
            rows.append(
                {
                    name: rng.uniform(-PIXEL_FACTOR_HALF_WIDTH[name], PIXEL_FACTOR_HALF_WIDTH[name])
                    for name in names
                }
            )
        return rows

    a = sample_matrix()
    b = sample_matrix()
    ya = [_evaluate_gains(p_fus_mw=p_fus_mw, q_sci=q_sci, plant_config=plant_config, factors=row) for row in a]
    yb = [_evaluate_gains(p_fus_mw=p_fus_mw, q_sci=q_sci, plant_config=plant_config, factors=row) for row in b]

    first_order: Dict[str, Dict[str, float]] = {gain: {} for gain in ("q_sci", "q_eng", "q_wall")}
    for i, name in enumerate(names):
        ab = []
        for row_a, row_b in zip(a, b):
            mixed = dict(row_a)
            mixed[name] = row_b[name]
            ab.append(mixed)
        yab = [
            _evaluate_gains(p_fus_mw=p_fus_mw, q_sci=q_sci, plant_config=plant_config, factors=row)
            for row in ab
        ]
        for gain in first_order:
            ya_g = [row[gain] for row in ya]
            yb_g = [row[gain] for row in yb]
            yab_g = [row[gain] for row in yab]
            var_y = _variance(ya_g + yb_g)
            if var_y <= 0:
                first_order[gain][name] = 0.0
                continue
            # Saltelli 2010 first-order: V_i = (1/n) sum yB (yAB_i - yA)
            vi = sum(yb_g[j] * (yab_g[j] - ya_g[j]) for j in range(n)) / n
            first_order[gain][name] = max(vi / var_y, 0.0)

    ranks: Dict[str, Dict[str, int]] = {}
    for gain in first_order:
        ordered = sorted(names, key=lambda n: first_order[gain][n], reverse=True)
        ranks[gain] = {name: i + 1 for i, name in enumerate(ordered)}
    return {
        "method": "sobol_saltelli_first_order",
        "n": n,
        "seed": seed,
        "first_order": first_order,
        "ranks": ranks,
        "n_factors": k,
    }


def _variance(samples: Sequence[float]) -> float:
    if len(samples) < 2:
        return 0.0
    mean = sum(samples) / len(samples)
    return sum((x - mean) ** 2 for x in samples) / (len(samples) - 1)


def analyze_sensitivity(
    *,
    family: str,
    outputs: Dict[str, Any],
    plant_config: str = "eu_demo_fixed",
) -> Dict[str, Any]:
    if family != "tokamak" or not outputs.get("q_sci", {}).get("value"):
        empty_ranks = {gain: {name: None for name in COMPOSITE_CHILDREN} for gain in ("q_sci", "q_eng", "q_wall")}
        return {
            "status": "UNVALIDATED",
            "morris": None,
            "sobol": None,
            "dominant_pixel": {"q_sci": None, "q_eng": None, "q_wall": None},
            "pixel_ranks": empty_ranks,
            "gain_quantity_ranks": {"q_sci": None, "q_eng": None, "q_wall": None},
            "notes": "No numeric sensitivity ranks for a disabled or unmodeled family.",
        }
    p_fus = float(to_fraction(outputs["p_fus_mw"]["value"]))
    q_sci = float(to_fraction(outputs["q_sci"]["value"]))
    morris = morris_ranks(p_fus_mw=p_fus, q_sci=q_sci, plant_config=plant_config)
    sobol = sobol_ranks(p_fus_mw=p_fus, q_sci=q_sci, plant_config=plant_config)
    dominant = {}
    quantity_ranks = {}
    for gain in ("q_sci", "q_eng", "q_wall"):
        # Prefer Sobol; break ties with Morris mu_star.
        ordered = sorted(
            COMPOSITE_CHILDREN,
            key=lambda name: (
                sobol["first_order"][gain][name],
                morris["mu_star"][gain][name],
            ),
            reverse=True,
        )
        dominant[gain] = ordered[0]
        quantity_ranks[gain] = 1
        sobol["ranks"][gain] = {name: i + 1 for i, name in enumerate(ordered)}
    return {
        "status": "UNVALIDATED",
        "morris": morris,
        "sobol": sobol,
        "dominant_pixel": dominant,
        "pixel_ranks": sobol["ranks"],
        "gain_quantity_ranks": quantity_ranks,
        "notes": (
            "Ranks are separate for Q_sci, Q_eng, and Q_wall. "
            "A rank of 1 means that pixel's delta dominates that gain's spread."
        ),
    }


def quantity_sensitivity_ranks(sensitivity: Dict[str, Any]) -> Dict[str, int]:
    """Map gain names to a run-level sensitivity rank (always 1: each gain is ranked on its own)."""
    ranks = sensitivity.get("gain_quantity_ranks") or {}
    out = {}
    for gain in ("q_sci", "q_eng", "q_wall"):
        value = ranks.get(gain)
        if value is not None:
            out[gain] = int(value)
    # Also rank pixel-owned outputs by the pixel rank for Q_eng as a default
    # composite view; gains keep their own independent rank of 1.
    pixel_ranks = (sensitivity.get("pixel_ranks") or {}).get("q_eng") or {}
    mapping = {
        "p_fus_mw": "core_plasma",
        "p_aux_mw": "heating",
        "p_th_mw": "balance_of_plant",
        "p_gross_mw": "balance_of_plant",
        "p_recirc_mw": "balance_of_plant",
        "p_net_mw": "balance_of_plant",
        "tbr": "blanket_tritium",
        "q_peak_mw_m2": "exhaust_divertor",
        "capital_usd": "balance_of_plant",
    }
    for qty, pixel in mapping.items():
        rank = pixel_ranks.get(pixel)
        if rank is not None:
            out[qty] = int(rank)
    return out
