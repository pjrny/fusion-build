"""Typed metadata for every MODULE_REGISTRY catalog tool.

Each of the 146 solvers/datasets is annotated with family, subsystem role,
license, maturity tier, and open/closed access. Annotations are derived from
the catalog fields; they do not enable any solver.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from fusion_build.registry import FAMILY_SLUGS, catalog_entries, load_registry

SUBSYSTEM_ROLES = (
    "core_plasma",
    "heating",
    "magnets_driver",
    "blanket_tritium",
    "exhaust_divertor",
    "balance_of_plant",
    "controls",
    "dataset",
    "infrastructure",
)

MATURITY_TIERS = (
    "tier0_kernel",
    "tier1_reduced",
    "tier2_high_fidelity",
    "tier3_experimental",
    "infrastructure",
    "licensed_restricted",
    "early_or_gap",
)

OPEN_CLASSES = frozenset({"open_source", "open_dataset", "open_reference"})
CLOSED_CLASSES = frozenset({"export_controlled", "licensed_or_registration"})

CATEGORY_ROLE = {
    "Core transport and integrated modelling": "core_plasma",
    "Turbulence and gyrokinetics": "core_plasma",
    "Fast particles, alphas, heating and current drive": "heating",
    "Equilibrium and MHD (tokamak and stellarator)": "magnets_driver",
    "Magnets and superconductors": "magnets_driver",
    "Neutronics, blanket, tritium and materials": "blanket_tritium",
    "Edge, divertor and exhaust": "exhaust_divertor",
    "Plant, power balance and systems codes": "balance_of_plant",
    "Grid and VoidCity energy-layer bridge": "balance_of_plant",
    "Control, digital twins, RL and coupling/schema": "controls",
    "Benchmark and experimental datasets": "dataset",
    "Co-simulation and coupling orchestration": "infrastructure",
    "Hypergraph and sparse-tensor infrastructure": "infrastructure",
    "Numerical ODE/DAE solvers": "infrastructure",
    "Formal verification (Lean) and unpublished manuscripts": "infrastructure",
    "ML surrogates and physics-AI infrastructure": "infrastructure",
    "Documentation and reproducibility standards": "infrastructure",
    "Alternate concepts (ICF, Z-pinch, DPF, mirrors, FRC, MTF)": "core_plasma",
    "Homemade fusors / IEC": "core_plasma",
}

SHARED_FAMILIES = tuple(FAMILY_SLUGS.values())


@dataclass(frozen=True)
class ToolRecord:
    id: str
    name: str
    families: Tuple[str, ...]
    role: str
    license: str
    maturity_tier: str
    access: str  # "open" | "closed"
    access_class: str
    category: str
    devices: str
    runtime_status: str
    enabled: bool
    validation_gate: str
    url: str
    notes: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "families": list(self.families),
            "role": self.role,
            "license": self.license,
            "maturity_tier": self.maturity_tier,
            "access": self.access,
            "access_class": self.access_class,
            "category": self.category,
            "devices": self.devices,
            "runtime_status": self.runtime_status,
            "enabled": self.enabled,
            "validation_gate": self.validation_gate,
            "url": self.url,
            "notes": self.notes,
        }


def _contains_any(text: str, needles: Iterable[str]) -> bool:
    lowered = text.lower()
    return any(n.lower() in lowered for n in needles)


def infer_families(devices: str, category: str, name: str) -> Tuple[str, ...]:
    blob = f"{devices} {category} {name}"
    found: List[str] = []

    def add(slug: str) -> None:
        if slug not in found:
            found.append(slug)

    if _contains_any(blob, ("concept-agnostic", "any plasma", "any nuclear", "any blanket", "any ")):
        return SHARED_FAMILIES
    if devices.strip().lower() in {"any", "magnets", "magnets, coils", "magnets, structures",
                                   "magnets, blanket, structures", "blanket, fission",
                                   "blanket and structural materials", "blanket coolant, liquid metals",
                                   "fusion blankets", "grid / plant integration", "grid / market integration"}:
        return SHARED_FAMILIES

    if _contains_any(blob, ("spherical tokamak", "mast", "step")):
        add("spherical_tokamak")
    if _contains_any(blob, ("compact high-field", "sparc", "arc", "hts")):
        add("compact_hts")
        add("tokamak")
    if _contains_any(blob, ("tokamak", "diii-d", "iter", "east", "tcv", "jet", "c-mod")):
        add("tokamak")
    if _contains_any(blob, ("stellarator", "w7-x", "hsx", "helios")):
        add("stellarator")
    if _contains_any(blob, ("mirror", "tmx", "wham")):
        add("mirror")
    if _contains_any(blob, ("frc", "field-reversed")):
        add("frc")
    if _contains_any(blob, ("z-pinch", "z pinch", "dpf", "plasma focus", "rfp")):
        add("z_pinch_dpf")
    if _contains_any(blob, ("mtf", "magnetized target")):
        add("mtf")
    if _contains_any(blob, ("icf", "ife", "laser-plasma", "laser plasma", "nif")):
        add("laser_icf")
    if _contains_any(blob, ("fusor", "iec")):
        add("fusor_iec")
    if _contains_any(blob, ("all magnetic confinement",)):
        for slug in ("tokamak", "spherical_tokamak", "stellarator", "compact_hts", "mirror", "frc"):
            add(slug)

    if category.startswith("Alternate concepts"):
        if not found:
            for slug in ("laser_icf", "z_pinch_dpf", "mirror", "frc", "mtf"):
                add(slug)
    if category.startswith("Homemade fusors"):
        add("fusor_iec")

    if not found:
        return SHARED_FAMILIES
    return tuple(found)


def infer_role(category: str, name: str, devices: str) -> str:
    if category in CATEGORY_ROLE:
        role = CATEGORY_ROLE[category]
    else:
        role = "infrastructure"
    blob = f"{category} {name} {devices}".lower()
    if "heating" in blob or "current drive" in blob or "nbi" in blob:
        if role == "core_plasma" and "transport" not in blob:
            return "heating"
    if "direct converter" in blob:
        return "balance_of_plant"
    return role


def infer_maturity_tier(entry: Dict[str, Any]) -> str:
    access_class = entry.get("access_class") or ""
    runtime = entry.get("runtime_status") or ""
    category = entry.get("category") or ""
    if access_class in CLOSED_CLASSES or runtime == "external_licensed_or_restricted":
        return "licensed_restricted"
    if category == "Benchmark and experimental datasets" or access_class == "open_dataset":
        return "tier3_experimental"
    if category in {
        "Co-simulation and coupling orchestration",
        "Hypergraph and sparse-tensor infrastructure",
        "Numerical ODE/DAE solvers",
        "Formal verification (Lean) and unpublished manuscripts",
        "Documentation and reproducibility standards",
        "ML surrogates and physics-AI infrastructure",
        "Control, digital twins, RL and coupling/schema",
    }:
        return "infrastructure"
    if category in {
        "Alternate concepts (ICF, Z-pinch, DPF, mirrors, FRC, MTF)",
        "Homemade fusors / IEC",
    }:
        return "early_or_gap"
    if category in {
        "Turbulence and gyrokinetics",
        "Edge, divertor and exhaust",
        "Neutronics, blanket, tritium and materials",
        "Magnets and superconductors",
    }:
        return "tier2_high_fidelity"
    if category in {
        "Core transport and integrated modelling",
        "Equilibrium and MHD (tokamak and stellarator)",
        "Fast particles, alphas, heating and current drive",
        "Plant, power balance and systems codes",
        "Grid and VoidCity energy-layer bridge",
    }:
        return "tier1_reduced"
    return "infrastructure"


def infer_access(entry: Dict[str, Any]) -> str:
    access_class = entry.get("access_class") or ""
    if access_class in CLOSED_CLASSES:
        return "closed"
    license_text = (entry.get("license_access") or "").lower()
    closed_markers = (
        "licence agreement",
        "license agreement",
        "not openly distributed",
        "export-controlled",
        "export controlled",
        "registration",
    )
    if any(marker in license_text for marker in closed_markers):
        return "closed"
    if access_class in OPEN_CLASSES:
        return "open"
    return "closed"


def tool_from_entry(entry: Dict[str, Any]) -> ToolRecord:
    category = entry.get("category") or ""
    devices = entry.get("devices") or ""
    name = entry.get("name") or ""
    return ToolRecord(
        id=entry["id"],
        name=name,
        families=infer_families(devices, category, name),
        role=infer_role(category, name, devices),
        license=entry.get("license_access") or "UNKNOWN",
        maturity_tier=infer_maturity_tier(entry),
        access=infer_access(entry),
        access_class=entry.get("access_class") or "",
        category=category,
        devices=devices,
        runtime_status=entry.get("runtime_status") or "",
        enabled=bool(entry.get("enabled")),
        validation_gate=entry.get("validation_gate") or "",
        url=entry.get("url") or "",
        notes=entry.get("notes") or "",
    )


def load_tools(registry: Optional[Dict[str, Any]] = None) -> List[ToolRecord]:
    data = registry if registry is not None else load_registry()
    tools = [tool_from_entry(entry) for entry in catalog_entries(data)]
    if len(tools) != 146:
        raise ValueError(f"Expected 146 typed tools, found {len(tools)}")
    for tool in tools:
        if tool.role not in SUBSYSTEM_ROLES:
            raise ValueError(f"{tool.id} has invalid role {tool.role}")
        if tool.maturity_tier not in MATURITY_TIERS:
            raise ValueError(f"{tool.id} has invalid maturity_tier {tool.maturity_tier}")
        if tool.access not in {"open", "closed"}:
            raise ValueError(f"{tool.id} has invalid access {tool.access}")
        if not tool.families:
            raise ValueError(f"{tool.id} has no family assignment")
        if not tool.license:
            raise ValueError(f"{tool.id} is missing license")
    return tools


def tools_for_family(slug: str, tools: Optional[Sequence[ToolRecord]] = None) -> List[ToolRecord]:
    catalog = list(tools) if tools is not None else load_tools()
    return [tool for tool in catalog if slug in tool.families]


def tools_by_role(role: str, tools: Optional[Sequence[ToolRecord]] = None) -> List[ToolRecord]:
    catalog = list(tools) if tools is not None else load_tools()
    return [tool for tool in catalog if tool.role == role]
