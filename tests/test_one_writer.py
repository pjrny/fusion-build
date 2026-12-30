"""One writer per quantity; conflicting writes reject."""

from __future__ import annotations

from fractions import Fraction as F

from fusion_build.composites import QUANTITY_WRITERS, assert_one_writer_per_quantity
from fusion_build.families import run_tokamak_tier0
from fusion_build.pixel import HypergraphEngine, empty_composite, modeled_quantity


def test_quantity_writer_map_is_unique():
    assert_one_writer_per_quantity()
    owners = {}
    for quantity, (pixel, writer) in QUANTITY_WRITERS.items():
        owners.setdefault(quantity, set()).add((pixel, writer))
        assert len(owners[quantity]) == 1


def test_heating_owns_p_aux_core_owns_p_fus():
    out = run_tokamak_tier0()
    core = out["pixel_graph"]["children"]["core_plasma"]["state"]
    heating = out["pixel_graph"]["children"]["heating"]["state"]
    assert "p_fus_mw" in core
    assert "p_aux_mw" not in core
    assert "p_aux_mw" in heating
    assert heating["p_aux_mw"]["writer"] == "tier0_exact_kernel"


def test_second_writer_on_heating_p_aux_rejected():
    composite = empty_composite(pixel_id="PX", family="tokamak", operating_point={})
    engine = HypergraphEngine(composite)
    first = modeled_quantity("p_aux_mw", F(1), "MW", "tier0_exact_kernel", "VERIFIED", "PROVED")
    assert engine.apply_writes([("heating", first)], writer="tier0_exact_kernel") == "COMMITTED"
    conflict = modeled_quantity("p_aux_mw", F(2), "MW", "other_writer", "VERIFIED", "PROVED")
    status = engine.apply_writes([("heating", conflict)], writer="other_writer")
    assert status == "REJECTED_WRITER_CONFLICT"
    assert engine.composite.children["heating"].state["p_aux_mw"].value == F(1)
