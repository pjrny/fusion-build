"""Load MODULE_REGISTRY.json and expose the ten fusion family packs."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_REGISTRY_PATH = REPO_ROOT / "MODULE_REGISTRY.json"

FAMILY_SLUGS = {
    "FAM-A01": "tokamak",
    "FAM-A02": "spherical_tokamak",
    "FAM-A03": "stellarator",
    "FAM-A01C": "compact_hts",
    "FAM-A04": "mirror",
    "FAM-A05": "frc",
    "FAM-A06": "z_pinch_dpf",
    "FAM-A07": "mtf",
    "FAM-A08": "laser_icf",
    "FAM-IEC": "fusor_iec",
}


@dataclass(frozen=True)
class FamilyPack:
    id: str
    slug: str
    atlas_id: str
    name: str
    maturity: str
    enabled: bool
    active_tier: Optional[str]
    notes: str
    primary_solvers: List[str]
    primary_datasets: List[str]
    status: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "slug": self.slug,
            "atlas_id": self.atlas_id,
            "name": self.name,
            "maturity": self.maturity,
            "enabled": self.enabled,
            "active_tier": self.active_tier,
            "notes": self.notes,
            "primary_solvers": list(self.primary_solvers),
            "primary_datasets": list(self.primary_datasets),
            "status": self.status,
        }


def load_registry(path: Optional[Path] = None) -> Dict[str, Any]:
    registry_path = Path(path) if path is not None else DEFAULT_REGISTRY_PATH
    with registry_path.open(encoding="utf-8") as fh:
        data = json.load(fh)
    families = data.get("fusion_families", [])
    if len(families) != 10:
        raise ValueError(f"Expected 10 fusion families, found {len(families)}")
    catalog = data.get("solvers_and_datasets") or []
    expected = data.get("counts", {}).get("catalog_solvers_and_datasets")
    if expected is not None and len(catalog) != expected:
        raise ValueError(
            f"Expected {expected} catalog entries, found {len(catalog)}"
        )
    return data


def catalog_entries(registry: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    data = registry if registry is not None else load_registry()
    return list(data.get("solvers_and_datasets") or [])


def load_families(path: Optional[Path] = None) -> List[FamilyPack]:
    data = load_registry(path)
    packs: List[FamilyPack] = []
    for raw in data["fusion_families"]:
        family_id = raw["id"]
        slug = FAMILY_SLUGS.get(family_id)
        if slug is None:
            raise ValueError(f"Unmapped family id {family_id}")
        enabled = bool(raw.get("enabled"))
        status = "ACTIVE_TIER0" if enabled else "DISABLED_UNTIL_VALIDATED"
        packs.append(
            FamilyPack(
                id=family_id,
                slug=slug,
                atlas_id=raw["atlas_id"],
                name=raw["name"],
                maturity=raw["maturity"],
                enabled=enabled,
                active_tier=raw.get("active_tier"),
                notes=raw.get("notes") or "",
                primary_solvers=list(raw.get("primary_solvers") or []),
                primary_datasets=list(raw.get("primary_datasets") or []),
                status=status,
            )
        )
    if len(packs) != 10:
        raise ValueError("Family loader must return all 10 packs")
    return packs


def family_by_slug(slug: str, path: Optional[Path] = None) -> FamilyPack:
    for pack in load_families(path):
        if pack.slug == slug or pack.id == slug or pack.atlas_id == slug:
            return pack
    raise KeyError(f"Unknown fusion family {slug!r}")
