"""Family packs. Only the conventional tokamak pack runs at Tier 0."""

from __future__ import annotations

from fractions import Fraction
from typing import Any, Dict, Optional

from fusion_build.kernel import (
    STANDING_CONFIGS,
    PlantLedgerConfig,
    alpha_heating_fraction,
    plant_power_balance,
)
from fusion_build.pixel import (
    HypergraphEngine,
    PixelError,
    aggregate_composite,
    default_hyperedges,
    empty_composite,
    modeled_quantity,
    unknown_quantity,
)
from fusion_build.rational import frac_str, to_fraction
from fusion_build.registry import FamilyPack, family_by_slug, load_families

TIER0_WRITER = "tier0_exact_kernel"


def _null_gains() -> Dict[str, Any]:
    return {
        "q_sci": None,
        "q_eng": None,
        "q_wall": None,
        "p_fus_mw": None,
        "p_net_mw": None,
    }


def run_disabled_family(pack: FamilyPack, parameters: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Honest stub: unvalidated families return UNKNOWN, never invented numbers."""
    return {
        "family": pack.slug,
        "family_id": pack.id,
        "status": "DISABLED_UNTIL_VALIDATED",
        "maturity": pack.maturity,
        "reason": pack.notes or "Family pack is registered but not validated.",
        "evidence_label": "UNKNOWN",
        "tier": "OPEN",
        "outputs": _null_gains(),
        "pixel_graph": None,
        "parameters": parameters or {},
    }


def _plant_config(name: str) -> PlantLedgerConfig:
    if name not in STANDING_CONFIGS:
        raise ValueError(f"Unknown plant config {name!r}")
    return STANDING_CONFIGS[name]


def run_tokamak_tier0(
    *,
    p_fus_mw: Fraction | int | str = 675,
    q_sci: Fraction | int | str = 1000,
    plant_config: str = "eu_demo_fixed",
    pixel_id: str = "PX-TOK-675",
) -> Dict[str, Any]:
    """0-D tokamak power balance using the exact kernel."""
    pf = to_fraction(p_fus_mw)
    q = to_fraction(q_sci)
    cfg = _plant_config(plant_config)
    plant = plant_power_balance(pf, q, cfg)
    f_alpha = alpha_heating_fraction(q)

    operating_point = {
        "p_fus_mw": frac_str(pf),
        "q_sci": frac_str(q),
        "plant_config": plant_config,
    }
    composite = empty_composite(
        pixel_id=pixel_id, family="tokamak", operating_point=operating_point
    )
    composite.hyperedges = default_hyperedges()
    engine = HypergraphEngine(composite)

    core_writes = [
        (
            "core_plasma",
            modeled_quantity(
                "p_fus_mw",
                plant["p_fus_mw"],
                "MW",
                TIER0_WRITER,
                "VERIFIED",
                "PROVED",
                imas_path="summary.global_quantities.power_fusion",
            ),
        ),
        (
            "core_plasma",
            modeled_quantity(
                "p_aux_mw",
                plant["p_aux_mw"],
                "MW",
                TIER0_WRITER,
                "VERIFIED",
                "PROVED",
                imas_path="summary.global_quantities.power_additional",
            ),
        ),
        (
            "core_plasma",
            modeled_quantity(
                "q_sci",
                plant["q_sci"],
                "1",
                TIER0_WRITER,
                "VERIFIED",
                "PROVED",
                imas_path="summary.global_quantities.q_sci",
            ),
        ),
        (
            "core_plasma",
            modeled_quantity(
                "alpha_heating_fraction",
                f_alpha,
                "1",
                TIER0_WRITER,
                "VERIFIED",
                "PROVED",
            ),
        ),
    ]
    status = engine.apply_writes(core_writes, writer=TIER0_WRITER)
    if status != "COMMITTED":
        raise PixelError(status)

    plant_writes = [
        (
            "plant_recirculation",
            modeled_quantity(
                "p_th_mw", plant["p_th_mw"], "MW", TIER0_WRITER, cfg.evidence_label, _norm_tier(cfg.tier)
            ),
        ),
        (
            "plant_recirculation",
            modeled_quantity(
                "p_gross_mw",
                plant["p_gross_mw"],
                "MW",
                TIER0_WRITER,
                cfg.evidence_label,
                _norm_tier(cfg.tier),
            ),
        ),
        (
            "plant_recirculation",
            modeled_quantity(
                "p_pump_mw",
                plant["p_pump_mw"],
                "MW",
                TIER0_WRITER,
                cfg.evidence_label,
                _norm_tier(cfg.tier),
            ),
        ),
        (
            "plant_recirculation",
            modeled_quantity(
                "p_recirc_mw",
                plant["p_recirc_mw"],
                "MW",
                TIER0_WRITER,
                cfg.evidence_label,
                _norm_tier(cfg.tier),
            ),
        ),
        (
            "plant_recirculation",
            modeled_quantity(
                "p_net_mw",
                plant["p_net_mw"],
                "MW",
                TIER0_WRITER,
                cfg.evidence_label,
                _norm_tier(cfg.tier),
            ),
        ),
        (
            "plant_recirculation",
            modeled_quantity(
                "q_eng",
                plant["q_eng"],
                "1",
                TIER0_WRITER,
                cfg.evidence_label,
                _norm_tier(cfg.tier),
            ),
        ),
        (
            "plant_recirculation",
            modeled_quantity(
                "q_wall",
                plant["q_wall"],
                "1",
                TIER0_WRITER,
                cfg.evidence_label,
                _norm_tier(cfg.tier),
            ),
        ),
    ]
    status = engine.apply_writes(plant_writes, writer=TIER0_WRITER)
    if status != "COMMITTED":
        raise PixelError(status)

    # Magnets: geometry is a documented standing range, not a solved equilibrium.
    engine.apply_writes(
        [
            (
                "magnets",
                unknown_quantity(
                    "major_radius_m",
                    "m",
                    imas_path="equilibrium.time_slice.global_quantities.r0",
                    writer=TIER0_WRITER,
                ),
            )
        ],
        writer=TIER0_WRITER,
    )
    engine.apply_writes(
        [
            (
                "capital",
                unknown_quantity("capital_usd", "USD", writer=TIER0_WRITER),
            )
        ],
        writer=TIER0_WRITER,
    )

    engine.evaluate_power_balance()
    engine.evaluate_particle_balance()
    engine.evaluate_exhaust()
    engine.evaluate_plant_recirculation()

    aggregated = aggregate_composite(engine.composite)
    aggregated.parent.evidence_label = cfg.evidence_label
    aggregated.parent.tier = _norm_tier(cfg.tier)

    outputs = {
        "p_fus_mw": {"value": frac_str(plant["p_fus_mw"]), "unit": "MW"},
        "p_aux_mw": {"value": frac_str(plant["p_aux_mw"]), "unit": "MW"},
        "p_th_mw": {"value": frac_str(plant["p_th_mw"]), "unit": "MW"},
        "p_gross_mw": {"value": frac_str(plant["p_gross_mw"]), "unit": "MW"},
        "p_pump_mw": {"value": frac_str(plant["p_pump_mw"]), "unit": "MW"},
        "p_recirc_mw": {"value": frac_str(plant["p_recirc_mw"]), "unit": "MW"},
        "p_net_mw": {"value": frac_str(plant["p_net_mw"]), "unit": "MW"},
        "alpha_heating_fraction": {"value": frac_str(f_alpha), "unit": "1"},
        "q_sci": {"value": frac_str(plant["q_sci"]), "unit": "1"},
        "q_eng": {"value": frac_str(plant["q_eng"]), "unit": "1"},
        "q_wall": {"value": frac_str(plant["q_wall"]), "unit": "1"},
        "q_eng_ceiling": {"value": frac_str(plant["q_eng_ceiling"]), "unit": "1"},
        "q_wall_ceiling": {"value": frac_str(plant["q_wall_ceiling"]), "unit": "1"},
        "tbr": {"value": None, "unit": "1"},
        "q_peak_mw_m2": {"value": None, "unit": "MW/m^2"},
        "startup_inventory_kg": {"value": None, "unit": "kg"},
        "capital_usd": {"value": None, "unit": "USD"},
        "ai_energy_gain_credit": {"value": "0", "unit": "1"},
    }

    return {
        "family": "tokamak",
        "family_id": "FAM-A01",
        "status": "COMMITTED",
        "maturity": "high_open_stack",
        "reason": None,
        "evidence_label": cfg.evidence_label,
        "tier": _norm_tier(cfg.tier),
        "plant_config": plant_config,
        "plant_config_name": cfg.name,
        "outputs": outputs,
        "pixel_graph": aggregated.to_dict(),
        "gains": {
            "q_sci": frac_str(plant["q_sci"]),
            "q_eng": frac_str(plant["q_eng"]),
            "q_wall": frac_str(plant["q_wall"]),
        },
    }


def _norm_tier(tier: str) -> str:
    return tier.replace(" ", "_")


def run_family(family: str, parameters: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    params = dict(parameters or {})
    pack = family_by_slug(family)
    if pack.slug == "tokamak" and pack.enabled:
        return run_tokamak_tier0(
            p_fus_mw=params.get("p_fus_mw", 675),
            q_sci=params.get("q_sci", 1000),
            plant_config=params.get("plant_config", "eu_demo_fixed"),
            pixel_id=params.get("pixel_id", "PX-TOK-675"),
        )
    return run_disabled_family(pack, params)


def list_family_status() -> Dict[str, Any]:
    return {pack.slug: pack.to_dict() for pack in load_families()}
