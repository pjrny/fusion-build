"""All 146 catalog tools load with family, role, license, maturity, open/closed."""

from __future__ import annotations

from fusion_build.composites import all_composite_definitions, assert_one_writer_per_quantity
from fusion_build.pixel import COMPOSITE_CHILDREN
from fusion_build.tools import SUBSYSTEM_ROLES, load_tools, tools_for_family


def test_all_146_tools_have_typed_metadata():
    tools = load_tools()
    assert len(tools) == 146
    ids = [tool.id for tool in tools]
    assert len(ids) == len(set(ids))
    for tool in tools:
        assert tool.families
        assert tool.role in SUBSYSTEM_ROLES
        assert tool.license
        assert tool.maturity_tier
        assert tool.access in {"open", "closed"}
        payload = tool.to_dict()
        for key in ("family",):
            assert "families" in payload
        assert payload["role"]
        assert payload["license"]
        assert payload["maturity_tier"]
        assert payload["access"] in {"open", "closed"}


def test_closed_tools_are_flagged():
    tools = {tool.id: tool for tool in load_tools()}
    assert tools["FREG-070"].access == "closed"  # MCNP
    assert tools["FREG-071"].access == "closed"  # Serpent
    assert tools["FREG-094"].access == "closed"  # FLASH
    assert tools["FREG-001"].access == "open"    # TORAX
    assert tools["FREG-130"].role == "dataset"
    assert "tokamak" in tools["FREG-130"].families


def test_family_packs_include_tools_and_seven_subsystems():
    definitions = all_composite_definitions()
    assert len(definitions) == 10
    tokamak = next(d for d in definitions if d.family == "tokamak")
    assert tokamak.enabled is True
    assert tuple(s.role for s in tokamak.subsystems) == COMPOSITE_CHILDREN
    assert tokamak.tool_ids
    assert_one_writer_per_quantity(tokamak)
    for definition in definitions:
        assert tuple(s.role for s in definition.subsystems) == COMPOSITE_CHILDREN
        if definition.family != "tokamak":
            assert definition.enabled is False
            assert definition.status == "DISABLED_UNTIL_VALIDATED"


def test_tokamak_tools_include_equilibrium_challenge():
    tools = tools_for_family("tokamak")
    names = {tool.name for tool in tools}
    assert "Fusion Equilibrium Challenge" in names
    assert "TORAX" in names
