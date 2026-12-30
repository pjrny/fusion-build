"""Ten family packs: tokamak runs; others stay DISABLED_UNTIL_VALIDATED."""

from __future__ import annotations

from fusion_build.families import list_family_status, run_family
from fusion_build.registry import catalog_entries, load_families, load_registry


def test_registry_loads_ten_families_and_catalog():
    registry = load_registry()
    families = load_families()
    assert len(families) == 10
    catalog = catalog_entries(registry)
    assert len(catalog) == 146
    for entry in catalog:
        assert entry.get("runtime_status")
        assert entry.get("license_access")
        assert entry.get("access_class")


def test_only_tokamak_is_enabled():
    status = list_family_status()
    assert status["tokamak"]["status"] == "ACTIVE_TIER0"
    for slug, pack in status.items():
        if slug == "tokamak":
            continue
        assert pack["status"] == "DISABLED_UNTIL_VALIDATED"
        assert pack["enabled"] is False
        assert pack["maturity"]


def test_disabled_families_return_unknown_not_numbers():
    for slug in (
        "spherical_tokamak",
        "stellarator",
        "compact_hts",
        "mirror",
        "frc",
        "z_pinch_dpf",
        "mtf",
        "laser_icf",
        "fusor_iec",
    ):
        out = run_family(slug, {"p_fus_mw": 675, "q_sci": 1000})
        assert out["status"] == "DISABLED_UNTIL_VALIDATED"
        assert out["evidence_label"] == "UNKNOWN"
        assert out["outputs"]["q_sci"] is None
        assert out["outputs"]["q_eng"] is None
        assert out["outputs"]["q_wall"] is None
        assert out["maturity"]
        assert out["reason"]


def test_tokamak_tier0_separates_gains():
    out = run_family("tokamak", {"p_fus_mw": 675, "q_sci": 1000, "plant_config": "eu_demo_fixed"})
    assert out["status"] == "COMMITTED"
    assert out["gains"]["q_sci"] == "1000"
    assert out["gains"]["q_eng"] != out["gains"]["q_sci"]
    assert out["gains"]["q_wall"] != out["gains"]["q_eng"]
    assert out["outputs"]["ai_energy_gain_credit"]["value"] == "0"
