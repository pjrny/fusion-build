"""Composite reactor definitions built from seven subsystem pixels.

Tokamak is the first fully wired pack. The other nine families get honest
stubs: same pixel roles, all unmodeled quantities left null, pack disabled.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from fusion_build.pixel import COMPOSITE_CHILDREN
from fusion_build.registry import family_by_slug, load_families
from fusion_build.tools import ToolRecord, load_tools, tools_for_family

# One authoritative writer per quantity. Aggregation recomputes ratios.
QUANTITY_WRITERS: Dict[str, Tuple[str, str]] = {
    "p_fus_mw": ("core_plasma", "tier0_exact_kernel"),
    "q_sci": ("core_plasma", "tier0_exact_kernel"),
    "alpha_heating_fraction": ("core_plasma", "hyperedge.power_balance"),
    "knife_edge_sensitivity": ("core_plasma", "hyperedge.power_balance"),
    "p_aux_mw": ("heating", "tier0_exact_kernel"),
    "eta_h": ("heating", "tier0_exact_kernel"),
    "eta_th": ("balance_of_plant", "tier0_exact_kernel"),
    "f_pump": ("balance_of_plant", "tier0_exact_kernel"),
    "major_radius_m": ("magnets_driver", "tier0_exact_kernel"),
    "b0_t": ("magnets_driver", "tier0_exact_kernel"),
    "tbr": ("blanket_tritium", "hyperedge.particle_balance"),
    "startup_inventory_kg": ("blanket_tritium", "hyperedge.particle_balance"),
    "m_blanket": ("blanket_tritium", "tier0_exact_kernel"),
    "q_peak_mw_m2": ("exhaust_divertor", "hyperedge.exhaust"),
    "p_th_mw": ("balance_of_plant", "tier0_exact_kernel"),
    "p_gross_mw": ("balance_of_plant", "tier0_exact_kernel"),
    "p_pump_mw": ("balance_of_plant", "tier0_exact_kernel"),
    "p_recirc_mw": ("balance_of_plant", "tier0_exact_kernel"),
    "p_net_mw": ("balance_of_plant", "tier0_exact_kernel"),
    "q_eng": ("balance_of_plant", "tier0_exact_kernel"),
    "q_wall": ("balance_of_plant", "tier0_exact_kernel"),
    "capital_usd": ("balance_of_plant", "tier0_exact_kernel"),
    "control_precision_df": ("controls", "tier0_exact_kernel"),
}


@dataclass(frozen=True)
class SubsystemSpec:
    role: str
    writer: str
    modeled_quantities: Tuple[str, ...]
    unmodeled_quantities: Tuple[str, ...]
    notes: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "role": self.role,
            "writer": self.writer,
            "modeled_quantities": list(self.modeled_quantities),
            "unmodeled_quantities": list(self.unmodeled_quantities),
            "notes": self.notes,
        }


@dataclass(frozen=True)
class CompositeDefinition:
    family: str
    family_id: str
    enabled: bool
    status: str
    subsystems: Tuple[SubsystemSpec, ...]
    tool_ids: Tuple[str, ...]
    notes: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "family": self.family,
            "family_id": self.family_id,
            "enabled": self.enabled,
            "status": self.status,
            "subsystems": [s.to_dict() for s in self.subsystems],
            "tool_ids": list(self.tool_ids),
            "notes": self.notes,
            "quantity_writers": {
                qty: {"pixel": pixel, "writer": writer}
                for qty, (pixel, writer) in QUANTITY_WRITERS.items()
            },
        }


def _tokamak_subsystems() -> Tuple[SubsystemSpec, ...]:
    return (
        SubsystemSpec(
            role="core_plasma",
            writer="tier0_exact_kernel",
            modeled_quantities=("p_fus_mw", "q_sci", "alpha_heating_fraction", "knife_edge_sensitivity"),
            unmodeled_quantities=("t_i_kev", "n_e_m3", "tau_e_s"),
            notes="Tier-0 0-D power balance. TORAX/FUSE stay disabled until a P4 receipt.",
        ),
        SubsystemSpec(
            role="heating",
            writer="tier0_exact_kernel",
            modeled_quantities=("p_aux_mw", "eta_h"),
            unmodeled_quantities=("p_nbi_mw", "p_ech_mw", "p_ich_mw"),
            notes="P_aux = P_fus / Q_sci. Heating mix is unmodeled at Tier 0.",
        ),
        SubsystemSpec(
            role="magnets_driver",
            writer="tier0_exact_kernel",
            modeled_quantities=(),
            unmodeled_quantities=("major_radius_m", "b0_t"),
            notes="Geometry is a documented standing range, not a solved FreeGS equilibrium.",
        ),
        SubsystemSpec(
            role="blanket_tritium",
            writer="hyperedge.particle_balance",
            modeled_quantities=("m_blanket",),
            unmodeled_quantities=("tbr", "startup_inventory_kg"),
            notes="Blanket multiplier is a ledger assumption. TBR and inventory stay null.",
        ),
        SubsystemSpec(
            role="exhaust_divertor",
            writer="hyperedge.exhaust",
            modeled_quantities=(),
            unmodeled_quantities=("q_peak_mw_m2",),
            notes="Divertor heat flux is unmodeled. Null, never zero.",
        ),
        SubsystemSpec(
            role="balance_of_plant",
            writer="tier0_exact_kernel",
            modeled_quantities=(
                "p_th_mw",
                "p_gross_mw",
                "p_pump_mw",
                "p_recirc_mw",
                "p_net_mw",
                "q_eng",
                "q_wall",
                "eta_th",
                "f_pump",
            ),
            unmodeled_quantities=("capital_usd",),
            notes="Exact plant ledger. Q_eng and Q_wall stay separate from Q_sci.",
        ),
        SubsystemSpec(
            role="controls",
            writer="tier0_exact_kernel",
            modeled_quantities=("control_precision_df",),
            unmodeled_quantities=("burn_control_bandwidth_hz",),
            notes="F-01a control-precision band at the operating Q_sci. Closed-loop control is unmodeled.",
        ),
    )


def _stub_subsystems(family: str) -> Tuple[SubsystemSpec, ...]:
    notes = f"{family} pack is registered but not validated. All reduced-model outputs stay UNKNOWN."
    specs = []
    for role in COMPOSITE_CHILDREN:
        specs.append(
            SubsystemSpec(
                role=role,
                writer="unvalidated_stub",
                modeled_quantities=(),
                unmodeled_quantities=(),
                notes=notes,
            )
        )
    return tuple(specs)


def composite_definition(family: str, tools: Optional[List[ToolRecord]] = None) -> CompositeDefinition:
    pack = family_by_slug(family)
    catalog = tools if tools is not None else load_tools()
    family_tools = tools_for_family(pack.slug, catalog)
    if pack.slug == "tokamak" and pack.enabled:
        subsystems = _tokamak_subsystems()
        notes = "Conventional tokamak Tier-0 composite. Seven subsystem pixels, one writer per quantity."
    else:
        subsystems = _stub_subsystems(pack.slug)
        notes = pack.notes or "Family pack is registered but not validated."
    if tuple(s.role for s in subsystems) != COMPOSITE_CHILDREN:
        raise ValueError(f"Composite for {pack.slug} must list all seven subsystem roles")
    return CompositeDefinition(
        family=pack.slug,
        family_id=pack.id,
        enabled=pack.enabled,
        status=pack.status,
        subsystems=subsystems,
        tool_ids=tuple(tool.id for tool in family_tools),
        notes=notes,
    )


def all_composite_definitions() -> List[CompositeDefinition]:
    tools = load_tools()
    return [composite_definition(pack.slug, tools) for pack in load_families()]


def assert_one_writer_per_quantity(definition: Optional[CompositeDefinition] = None) -> None:
    seen: Dict[str, str] = {}
    mapping = QUANTITY_WRITERS
    for quantity, (pixel, writer) in mapping.items():
        key = quantity
        if key in seen and seen[key] != writer:
            raise ValueError(f"Quantity {quantity} has multiple writers")
        seen[key] = writer
        if definition is not None:
            roles = {s.role for s in definition.subsystems}
            if pixel not in roles:
                raise ValueError(f"{quantity} owner {pixel} is not a subsystem of {definition.family}")
