"""Family packs. Only the conventional tokamak pack runs at Tier 0."""

from __future__ import annotations

from fractions import Fraction
from typing import Any, Dict, Optional

from fusion_build.composites import QUANTITY_WRITERS, composite_definition
from fusion_build.kernel import (
    STANDING_CONFIGS,
    PlantLedgerConfig,
    alpha_heating_fraction,
    control_precision_df,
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
from fusion_build.tools import load_tools, tools_for_family

TIER0_WRITER = "tier0_exact_kernel"


def _null_gains() -> Dict[str, Any]:
    return {
        "q_sci": None,
        "q_eng": None,
        "q_wall": None,
        "p_fus_mw": None,
        "p_net_mw": None,
    }


def _stub_outputs() -> Dict[str, Any]:
    return {
        "q_sci": {"value": None, "unit": "1"},
        "q_eng": {"value": None, "unit": "1"},
        "q_wall": {"value": None, "unit": "1"},
        "p_fus_mw": {"value": None, "unit": "MW"},
        "p_net_mw": {"value": None, "unit": "MW"},
        "tbr": {"value": None, "unit": "1"},
        "q_peak_mw_m2": {"value": None, "unit": "MW/m^2"},
        "startup_inventory_kg": {"value": None, "unit": "kg"},
        "capital_usd": {"value": None, "unit": "USD"},
        "ai_energy_gain_credit": {"value": "0", "unit": "1"},
    }


def run_disabled_family(pack: FamilyPack, parameters: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Honest stub: unvalidated families return UNKNOWN, never invented numbers."""
    params = parameters or {}
    pixel_id = params.get("pixel_id", f"PX-{pack.slug.upper()}-STUB")
    composite = empty_composite(
        pixel_id=pixel_id,
        family=pack.slug,
        operating_point={"family": pack.slug, "status": "DISABLED_UNTIL_VALIDATED"},
    )
    composite.hyperedges = default_hyperedges()
    engine = HypergraphEngine(composite)
    unknown_writes = [
        ("core_plasma", unknown_quantity("q_sci", "1", writer="unvalidated_stub")),
        ("core_plasma", unknown_quantity("p_fus_mw", "MW", writer="unvalidated_stub")),
        ("heating", unknown_quantity("p_aux_mw", "MW", writer="unvalidated_stub")),
        ("magnets_driver", unknown_quantity("major_radius_m", "m", writer="unvalidated_stub")),
        ("blanket_tritium", unknown_quantity("tbr", "1", writer="unvalidated_stub")),
        ("exhaust_divertor", unknown_quantity("q_peak_mw_m2", "MW/m^2", writer="unvalidated_stub")),
        ("balance_of_plant", unknown_quantity("q_eng", "1", writer="unvalidated_stub")),
        ("balance_of_plant", unknown_quantity("q_wall", "1", writer="unvalidated_stub")),
        ("controls", unknown_quantity("control_precision_df", "1", writer="unvalidated_stub")),
    ]
    engine.apply_writes(unknown_writes, writer="unvalidated_stub")
    aggregated = aggregate_composite(engine.composite)
    definition = composite_definition(pack.slug)
    tools = [tool.to_dict() for tool in tools_for_family(pack.slug, load_tools())]
    return {
        "family": pack.slug,
        "family_id": pack.id,
        "status": "DISABLED_UNTIL_VALIDATED",
        "maturity": pack.maturity,
        "reason": pack.notes or "Family pack is registered but not validated.",
        "evidence_label": "UNKNOWN",
        "tier": "OPEN",
        "outputs": _null_gains(),
        "pixel_graph": aggregated.to_dict(),
        "composite_definition": definition.to_dict(),
        "tools": tools,
        "parameters": params,
        "gains": {"q_sci": None, "q_eng": None, "q_wall": None},
    }


def _plant_config(name: str) -> PlantLedgerConfig:
    if name not in STANDING_CONFIGS:
        raise ValueError(f"Unknown plant config {name!r}")
    return STANDING_CONFIGS[name]


def _norm_tier(tier: str) -> str:
    return tier.replace(" ", "_")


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
    df = control_precision_df(q, Fraction(1, 100))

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
                "q_sci",
                plant["q_sci"],
                "1",
                TIER0_WRITER,
                "VERIFIED",
                "PROVED",
                imas_path="summary.global_quantities.q_sci",
            ),
        ),
    ]
    status = engine.apply_writes(core_writes, writer=TIER0_WRITER)
    if status != "COMMITTED":
        raise PixelError(status)

    heating_writes = [
        (
            "heating",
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
            "heating",
            modeled_quantity(
                "eta_h",
                cfg.eta_h,
                "1",
                TIER0_WRITER,
                cfg.evidence_label,
                _norm_tier(cfg.tier),
            ),
        ),
    ]
    status = engine.apply_writes(heating_writes, writer=TIER0_WRITER)
    if status != "COMMITTED":
        raise PixelError(status)

    plant_writes = [
        (
            "balance_of_plant",
            modeled_quantity(
                "p_th_mw", plant["p_th_mw"], "MW", TIER0_WRITER, cfg.evidence_label, _norm_tier(cfg.tier)
            ),
        ),
        (
            "balance_of_plant",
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
            "balance_of_plant",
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
            "balance_of_plant",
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
            "balance_of_plant",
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
            "balance_of_plant",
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
            "balance_of_plant",
            modeled_quantity(
                "q_wall",
                plant["q_wall"],
                "1",
                TIER0_WRITER,
                cfg.evidence_label,
                _norm_tier(cfg.tier),
            ),
        ),
        (
            "balance_of_plant",
            modeled_quantity(
                "eta_th",
                cfg.eta_th,
                "1",
                TIER0_WRITER,
                cfg.evidence_label,
                _norm_tier(cfg.tier),
            ),
        ),
        (
            "balance_of_plant",
            modeled_quantity(
                "f_pump",
                cfg.f_pump,
                "1",
                TIER0_WRITER,
                cfg.evidence_label,
                _norm_tier(cfg.tier),
            ),
        ),
        (
            "balance_of_plant",
            unknown_quantity("capital_usd", "USD", writer=TIER0_WRITER),
        ),
    ]
    status = engine.apply_writes(plant_writes, writer=TIER0_WRITER)
    if status != "COMMITTED":
        raise PixelError(status)

    engine.apply_writes(
        [
            (
                "magnets_driver",
                unknown_quantity(
                    "major_radius_m",
                    "m",
                    imas_path="equilibrium.time_slice.global_quantities.r0",
                    writer=TIER0_WRITER,
                ),
            ),
            (
                "magnets_driver",
                unknown_quantity("b0_t", "T", writer=TIER0_WRITER),
            ),
        ],
        writer=TIER0_WRITER,
    )
    engine.apply_writes(
        [
            (
                "blanket_tritium",
                modeled_quantity(
                    "m_blanket",
                    cfg.m_blanket,
                    "1",
                    TIER0_WRITER,
                    cfg.evidence_label,
                    _norm_tier(cfg.tier),
                ),
            )
        ],
        writer=TIER0_WRITER,
    )
    engine.apply_writes(
        [
            (
                "controls",
                modeled_quantity(
                    "control_precision_df",
                    df,
                    "1",
                    TIER0_WRITER,
                    "VERIFIED",
                    "PROVED",
                ),
            ),
            (
                "controls",
                unknown_quantity("burn_control_bandwidth_hz", "Hz", writer=TIER0_WRITER),
            ),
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
        "eta_h": {"value": frac_str(cfg.eta_h), "unit": "1"},
        "eta_th": {"value": frac_str(cfg.eta_th), "unit": "1"},
        "f_pump": {"value": frac_str(cfg.f_pump), "unit": "1"},
        "m_blanket": {"value": frac_str(cfg.m_blanket), "unit": "1"},
        "control_precision_df": {"value": frac_str(df), "unit": "1"},
        "tbr": {"value": None, "unit": "1"},
        "q_peak_mw_m2": {"value": None, "unit": "MW/m^2"},
        "startup_inventory_kg": {"value": None, "unit": "kg"},
        "capital_usd": {"value": None, "unit": "USD"},
        "ai_energy_gain_credit": {"value": "0", "unit": "1"},
    }

    definition = composite_definition("tokamak")
    tools = [tool.to_dict() for tool in tools_for_family("tokamak", load_tools())]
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
        "composite_definition": definition.to_dict(),
        "tools": tools,
        "quantity_writers": {
            qty: {"pixel": pixel, "writer": writer}
            for qty, (pixel, writer) in QUANTITY_WRITERS.items()
        },
        "gains": {
            "q_sci": frac_str(plant["q_sci"]),
            "q_eng": frac_str(plant["q_eng"]),
            "q_wall": frac_str(plant["q_wall"]),
        },
    }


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
    tools = load_tools()
    out: Dict[str, Any] = {}
    for pack in load_families():
        payload = pack.to_dict()
        payload["composite"] = composite_definition(pack.slug, tools).to_dict()
        payload["tools"] = [tool.to_dict() for tool in tools_for_family(pack.slug, tools)]
        payload["tool_count"] = len(payload["tools"])
        out[pack.slug] = payload
    return out
