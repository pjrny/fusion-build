"""Typed fusion pixels, composite reactors, and coupling hyperedges.

A pixel is a node in a multiscale hypergraph, not a screen pixel. Every
quantity has exactly one authoritative writer. Absent models stay None.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any, Dict, List, Optional, Sequence, Tuple

from fusion_build.kernel import canonical_digest
from fusion_build.rational import frac_str, json_ready, to_fraction

EVIDENCE_LABELS = ("VERIFIED", "PLAUSIBLE", "SPECULATIVE", "UNKNOWN")
TIERS = ("PROVED", "CONDITIONAL", "OPEN", "SEMANTICALLY_UNVERIFIED")

# User-facing composite children for this build.
COMPOSITE_CHILDREN = (
    "core_plasma",
    "heating",
    "magnets_driver",
    "blanket_tritium",
    "exhaust_divertor",
    "balance_of_plant",
    "controls",
)

# Extensive quantities that must be owned by exactly one child.
EXTENSIVE_OWNERS = {
    "p_fus_mw": "core_plasma",
    "p_aux_mw": "heating",
    "p_th_mw": "balance_of_plant",
    "p_gross_mw": "balance_of_plant",
    "p_pump_mw": "balance_of_plant",
    "p_recirc_mw": "balance_of_plant",
    "p_net_mw": "balance_of_plant",
    "capital_usd": "balance_of_plant",
}


class PixelError(ValueError):
    """Raised when a pixel invariant is violated."""


@dataclass
class Quantity:
    """One typed state channel with units, writer, and evidence."""

    name: str
    value: Optional[Fraction]
    unit: str
    writer: Optional[str]
    evidence_label: str
    tier: str
    imas_path: Optional[str] = None
    delta: Optional[Dict[str, Any]] = None
    evidence_source: Optional[Dict[str, Any]] = None
    calibration_status: Optional[str] = None
    sensitivity_rank: Optional[int] = None

    def __post_init__(self) -> None:
        if self.evidence_label not in EVIDENCE_LABELS:
            raise PixelError(f"Invalid evidence_label {self.evidence_label!r}")
        if self.tier not in TIERS:
            raise PixelError(f"Invalid tier {self.tier!r}")
        if self.value is not None and not isinstance(self.value, Fraction):
            self.value = to_fraction(self.value)

    def to_dict(self) -> Dict[str, Any]:
        payload = {
            "name": self.name,
            "value": frac_str(self.value),
            "unit": self.unit,
            "writer": self.writer,
            "evidence_label": self.evidence_label,
            "tier": self.tier,
            "imas_path": self.imas_path,
        }
        if self.delta is not None:
            payload["delta"] = self.delta
        if self.evidence_source is not None:
            payload["evidence_source"] = self.evidence_source
        if self.calibration_status is not None:
            payload["calibration_status"] = self.calibration_status
        if self.sensitivity_rank is not None:
            payload["sensitivity_rank"] = self.sensitivity_rank
        return payload


@dataclass
class Pixel:
    """One typed node at a single operating point."""

    id: str
    family: str
    operating_point: Dict[str, Any]
    role: str
    state: Dict[str, Quantity] = field(default_factory=dict)
    evidence_label: str = "UNKNOWN"
    tier: str = "OPEN"
    parent_id: Optional[str] = None

    def __post_init__(self) -> None:
        if self.evidence_label not in EVIDENCE_LABELS:
            raise PixelError(f"Invalid evidence_label {self.evidence_label!r}")
        if self.tier not in TIERS:
            raise PixelError(f"Invalid tier {self.tier!r}")

    def get(self, name: str) -> Optional[Quantity]:
        return self.state.get(name)

    def value(self, name: str) -> Optional[Fraction]:
        qty = self.state.get(name)
        return None if qty is None else qty.value

    def write(self, quantity: Quantity) -> None:
        existing = self.state.get(quantity.name)
        if existing is not None and existing.writer not in (None, quantity.writer):
            raise PixelError(
                f"REJECTED_WRITER_CONFLICT: {self.id}.{quantity.name} "
                f"owned by {existing.writer}, refused write from {quantity.writer}"
            )
        self.state[quantity.name] = quantity

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "family": self.family,
            "role": self.role,
            "parent_id": self.parent_id,
            "operating_point": json_ready(self.operating_point),
            "evidence_label": self.evidence_label,
            "tier": self.tier,
            "state": {k: v.to_dict() for k, v in sorted(self.state.items())},
        }


@dataclass
class Hyperedge:
    """Multi-way coupling equation with exactly one writer per output quantity."""

    id: str
    kind: str
    participants: Tuple[str, ...]
    writer: str
    outputs: Tuple[str, ...]
    status: str = "PENDING"
    notes: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "participants": list(self.participants),
            "writer": self.writer,
            "outputs": list(self.outputs),
            "status": self.status,
            "notes": self.notes,
        }


@dataclass
class CompositePixel:
    """Reactor parent plus seven subsystem children, aggregated without double counting."""

    parent: Pixel
    children: Dict[str, Pixel]
    hyperedges: List[Hyperedge] = field(default_factory=list)

    def child(self, role: str) -> Pixel:
        if role not in self.children:
            raise PixelError(f"Unknown child role {role!r}")
        return self.children[role]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "parent": self.parent.to_dict(),
            "children": {k: v.to_dict() for k, v in self.children.items()},
            "hyperedges": [h.to_dict() for h in self.hyperedges],
        }


def unknown_quantity(
    name: str,
    unit: str,
    *,
    imas_path: Optional[str] = None,
    writer: Optional[str] = None,
) -> Quantity:
    return Quantity(
        name=name,
        value=None,
        unit=unit,
        writer=writer,
        evidence_label="UNKNOWN",
        tier="OPEN",
        imas_path=imas_path,
    )


def modeled_quantity(
    name: str,
    value: Fraction,
    unit: str,
    writer: str,
    evidence_label: str,
    tier: str,
    *,
    imas_path: Optional[str] = None,
) -> Quantity:
    return Quantity(
        name=name,
        value=value,
        unit=unit,
        writer=writer,
        evidence_label=evidence_label,
        tier=tier,
        imas_path=imas_path,
    )


def empty_composite(
    *,
    pixel_id: str,
    family: str,
    operating_point: Dict[str, Any],
) -> CompositePixel:
    parent = Pixel(
        id=pixel_id,
        family=family,
        operating_point=operating_point,
        role="reactor_composite",
        evidence_label="UNKNOWN",
        tier="OPEN",
    )
    children: Dict[str, Pixel] = {}
    for role in COMPOSITE_CHILDREN:
        children[role] = Pixel(
            id=f"{pixel_id}:{role}",
            family=family,
            operating_point=operating_point,
            role=role,
            parent_id=pixel_id,
            evidence_label="UNKNOWN",
            tier="OPEN",
        )
    return CompositePixel(parent=parent, children=children)


def _owned_values(composite: CompositePixel, quantity: str) -> List[Tuple[str, Fraction]]:
    found: List[Tuple[str, Fraction]] = []
    for role, child in composite.children.items():
        qty = child.get(quantity)
        if qty is not None and qty.value is not None:
            found.append((role, qty.value))
    return found


def aggregate_composite(composite: CompositePixel) -> CompositePixel:
    """Lift child extensive totals to the parent. Ratios are recomputed, never averaged.

    Double counting is rejected: an extensive quantity may appear on only one child.
    """
    snapshot = deepcopy(composite)
    parent = snapshot.parent

    for quantity, owner in EXTENSIVE_OWNERS.items():
        owned = _owned_values(snapshot, quantity)
        if not owned:
            parent.state[quantity] = unknown_quantity(
                quantity,
                unit=_unit_for(quantity),
                imas_path=_imas_for(quantity),
            )
            continue
        roles = [role for role, _ in owned]
        if len(owned) > 1:
            raise PixelError(
                f"DOUBLE_COUNT: {quantity} written by {roles}; owner must be {owner}"
            )
        role, value = owned[0]
        if role != owner:
            raise PixelError(
                f"DOUBLE_COUNT: {quantity} owned by {owner}, found on {role}"
            )
        src = snapshot.children[role].state[quantity]
        parent.write(
            Quantity(
                name=quantity,
                value=value,
                unit=src.unit,
                writer="aggregator",
                evidence_label=src.evidence_label,
                tier=src.tier,
                imas_path=src.imas_path,
            )
        )

    p_fus = parent.value("p_fus_mw")
    p_aux = parent.value("p_aux_mw")
    p_gross = parent.value("p_gross_mw")
    p_recirc = parent.value("p_recirc_mw")

    parent.state["q_sci"] = _ratio_quantity(
        "q_sci", p_fus, p_aux, "1", "summary.global_quantities.q_sci"
    )
    parent.state["q_eng"] = _ratio_quantity(
        "q_eng", p_gross, p_recirc, "1", "plant_balance.q_eng"
    )
    parent.state["q_wall"] = _ratio_quantity(
        "q_wall", p_fus, p_recirc, "1", "plant_balance.q_wall"
    )

    labels = [c.evidence_label for c in snapshot.children.values()]
    if any(lbl == "UNKNOWN" for lbl in labels) and parent.evidence_label == "UNKNOWN":
        parent.evidence_label = "UNKNOWN"
    return snapshot


def _ratio_quantity(
    name: str,
    numerator: Optional[Fraction],
    denominator: Optional[Fraction],
    unit: str,
    imas_path: str,
) -> Quantity:
    if numerator is None or denominator is None or denominator == 0:
        return unknown_quantity(name, unit, imas_path=imas_path, writer="aggregator")
    return modeled_quantity(
        name,
        numerator / denominator,
        unit,
        writer="aggregator",
        evidence_label="VERIFIED",
        tier="PROVED",
        imas_path=imas_path,
    )


def _unit_for(quantity: str) -> str:
    if quantity.endswith("_mw"):
        return "MW"
    if quantity.endswith("_usd"):
        return "USD"
    return "1"


def _imas_for(quantity: str) -> str:
    mapping = {
        "p_fus_mw": "summary.global_quantities.power_fusion",
        "p_aux_mw": "summary.global_quantities.power_additional",
        "p_th_mw": "plant_balance.p_th",
        "p_gross_mw": "plant_balance.p_gross",
        "p_pump_mw": "plant_balance.p_pump",
        "p_recirc_mw": "plant_balance.p_recirc",
        "p_net_mw": "plant_balance.p_net",
        "capital_usd": "plant_balance.capital",
    }
    return mapping.get(quantity, quantity)


class HypergraphEngine:
    """Apply coupling hyperedges transactionally. Conflict or nonconvergence rolls back."""

    def __init__(self, composite: CompositePixel) -> None:
        self.composite = composite
        self._writers: Dict[Tuple[str, str], str] = {}

    def snapshot(self) -> CompositePixel:
        return deepcopy(self.composite)

    def restore(self, snapshot: CompositePixel) -> None:
        self.composite = snapshot

    def claim_writer(self, pixel_id: str, quantity: str, writer: str) -> None:
        key = (pixel_id, quantity)
        current = self._writers.get(key)
        if current is not None and current != writer:
            raise PixelError(
                f"REJECTED_WRITER_CONFLICT: {pixel_id}.{quantity} owned by {current}"
            )
        self._writers[key] = writer

    def apply_writes(
        self,
        writes: Sequence[Tuple[str, Quantity]],
        *,
        writer: str,
    ) -> str:
        snap = self.snapshot()
        try:
            for role, quantity in writes:
                pixel = (
                    self.composite.parent
                    if role == "reactor_composite"
                    else self.composite.child(role)
                )
                self.claim_writer(pixel.id, quantity.name, writer)
                if quantity.writer is None:
                    quantity.writer = writer
                elif quantity.writer != writer:
                    raise PixelError("REJECTED_WRITER_CONFLICT: quantity writer mismatch")
                pixel.write(quantity)
            return "COMMITTED"
        except PixelError:
            self.restore(snap)
            return "REJECTED_WRITER_CONFLICT"

    def evaluate_power_balance(self) -> str:
        return self._evaluate_edge("power_balance", self._power_balance_writes)

    def evaluate_particle_balance(self) -> str:
        return self._evaluate_edge("particle_balance", self._particle_balance_writes)

    def evaluate_exhaust(self) -> str:
        return self._evaluate_edge("exhaust", self._exhaust_writes)

    def evaluate_plant_recirculation(self) -> str:
        return self._evaluate_edge("plant_recirculation", self._plant_writes)

    def _evaluate_edge(self, kind: str, fn) -> str:
        snap = self.snapshot()
        try:
            status = fn()
            if status == "NONCONVERGED":
                self.restore(snap)
                self._mark_edge(kind, "NONCONVERGED")
                return "NONCONVERGED"
            self._mark_edge(kind, status)
            return status
        except PixelError:
            self.restore(snap)
            self._mark_edge(kind, "REJECTED_WRITER_CONFLICT")
            return "REJECTED_WRITER_CONFLICT"

    def _mark_edge(self, kind: str, status: str) -> None:
        for edge in self.composite.hyperedges:
            if edge.kind == kind:
                edge.status = status

    def _power_balance_writes(self) -> str:
        core = self.composite.child("core_plasma")
        q_sci = core.value("q_sci")
        p_fus = core.value("p_fus_mw")
        if q_sci is None or p_fus is None:
            writes = [
                ("core_plasma", unknown_quantity("alpha_heating_fraction", "1")),
            ]
            status = self.apply_writes(writes, writer="hyperedge.power_balance")
            return "UNMODELED" if status == "COMMITTED" else status
        from fusion_build.kernel import alpha_heating_fraction, knife_edge_sensitivity

        f_alpha = alpha_heating_fraction(q_sci)
        writes = [
            (
                "core_plasma",
                modeled_quantity(
                    "alpha_heating_fraction",
                    f_alpha,
                    "1",
                    "hyperedge.power_balance",
                    "VERIFIED",
                    "PROVED",
                    imas_path="summary.global_quantities.alpha_heating_fraction",
                ),
            ),
            (
                "core_plasma",
                modeled_quantity(
                    "knife_edge_sensitivity",
                    knife_edge_sensitivity(q_sci),
                    "1",
                    "hyperedge.power_balance",
                    "VERIFIED",
                    "PROVED",
                ),
            ),
        ]
        return self.apply_writes(writes, writer="hyperedge.power_balance")

    def _particle_balance_writes(self) -> str:
        # Tier 0 does not model tritium inventory or TBR. Propagate UNKNOWN.
        writes = [
            (
                "blanket_tritium",
                unknown_quantity(
                    "tbr",
                    "1",
                    imas_path="blanket.tbr",
                    writer="hyperedge.particle_balance",
                ),
            ),
            (
                "blanket_tritium",
                unknown_quantity(
                    "startup_inventory_kg",
                    "kg",
                    imas_path="fuel_cycle.startup_inventory",
                    writer="hyperedge.particle_balance",
                ),
            ),
        ]
        status = self.apply_writes(writes, writer="hyperedge.particle_balance")
        return "UNMODELED" if status == "COMMITTED" else status

    def _exhaust_writes(self) -> str:
        writes = [
            (
                "exhaust_divertor",
                unknown_quantity(
                    "q_peak_mw_m2",
                    "MW/m^2",
                    imas_path="divertors.power_flux_peak",
                    writer="hyperedge.exhaust",
                ),
            )
        ]
        status = self.apply_writes(writes, writer="hyperedge.exhaust")
        return "UNMODELED" if status == "COMMITTED" else status

    def _plant_writes(self) -> str:
        plant = self.composite.child("balance_of_plant")
        if plant.value("p_recirc_mw") is None:
            return "UNMODELED"
        return "COMMITTED"


def default_hyperedges() -> List[Hyperedge]:
    return [
        Hyperedge(
            id="H-power-balance",
            kind="power_balance",
            participants=("core_plasma", "heating", "blanket_tritium", "balance_of_plant"),
            writer="hyperedge.power_balance",
            outputs=("alpha_heating_fraction", "knife_edge_sensitivity"),
        ),
        Hyperedge(
            id="H-particle-balance",
            kind="particle_balance",
            participants=("core_plasma", "blanket_tritium"),
            writer="hyperedge.particle_balance",
            outputs=("tbr", "startup_inventory_kg"),
        ),
        Hyperedge(
            id="H-exhaust",
            kind="exhaust",
            participants=("core_plasma", "exhaust_divertor"),
            writer="hyperedge.exhaust",
            outputs=("q_peak_mw_m2",),
        ),
        Hyperedge(
            id="H-plant-recirc",
            kind="plant_recirculation",
            participants=("core_plasma", "heating", "balance_of_plant"),
            writer="hyperedge.plant_recirculation",
            outputs=("q_eng", "q_wall", "p_net_mw"),
        ),
        Hyperedge(
            id="H-heating",
            kind="heating",
            participants=("core_plasma", "heating"),
            writer="hyperedge.heating",
            outputs=("p_aux_mw",),
        ),
        Hyperedge(
            id="H-controls",
            kind="controls",
            participants=("core_plasma", "controls"),
            writer="hyperedge.controls",
            outputs=("control_precision_df",),
        ),
    ]


def pixel_graph_digest(composite: CompositePixel) -> str:
    return canonical_digest(composite.to_dict())
