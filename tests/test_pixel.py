"""Composite pixel aggregation, single-writer, and hyperedge rollback."""

from __future__ import annotations

from fractions import Fraction as F

import pytest

from fusion_build.families import run_tokamak_tier0
from fusion_build.pixel import (
    COMPOSITE_CHILDREN,
    HypergraphEngine,
    PixelError,
    aggregate_composite,
    empty_composite,
    modeled_quantity,
    unknown_quantity,
)


def test_composite_has_seven_children():
    out = run_tokamak_tier0()
    children = out["pixel_graph"]["children"]
    assert set(children) == set(COMPOSITE_CHILDREN)
    assert len(COMPOSITE_CHILDREN) == 7


def test_parent_gains_recomputed_from_extensive_totals():
    out = run_tokamak_tier0()
    parent = out["pixel_graph"]["parent"]["state"]
    core = out["pixel_graph"]["children"]["core_plasma"]["state"]
    plant = out["pixel_graph"]["children"]["balance_of_plant"]["state"]
    heating = out["pixel_graph"]["children"]["heating"]["state"]
    assert parent["p_fus_mw"]["value"] == core["p_fus_mw"]["value"]
    assert parent["p_aux_mw"]["value"] == heating["p_aux_mw"]["value"]
    assert parent["p_net_mw"]["value"] == plant["p_net_mw"]["value"]
    assert parent["q_sci"]["value"] == "1000"
    assert parent["q_eng"]["value"] == plant["q_eng"]["value"]
    assert parent["q_wall"]["value"] == plant["q_wall"]["value"]
    assert parent["q_sci"]["value"] != parent["q_eng"]["value"]


def test_unmodeled_children_stay_null():
    out = run_tokamak_tier0()
    exhaust = out["pixel_graph"]["children"]["exhaust_divertor"]["state"]
    blanket = out["pixel_graph"]["children"]["blanket_tritium"]["state"]
    plant = out["pixel_graph"]["children"]["balance_of_plant"]["state"]
    magnets = out["pixel_graph"]["children"]["magnets_driver"]["state"]
    assert exhaust["q_peak_mw_m2"]["value"] is None
    assert blanket["tbr"]["value"] is None
    assert blanket["startup_inventory_kg"]["value"] is None
    assert plant["capital_usd"]["value"] is None
    assert magnets["major_radius_m"]["value"] is None
    assert out["outputs"]["tbr"]["value"] is None
    assert out["outputs"]["capital_usd"]["value"] is None


def test_double_count_rejected():
    composite = empty_composite(
        pixel_id="PX", family="tokamak", operating_point={"p_fus_mw": "675"}
    )
    qty = modeled_quantity("p_fus_mw", F(675), "MW", "a", "VERIFIED", "PROVED")
    composite.children["core_plasma"].write(qty)
    composite.children["balance_of_plant"].write(
        modeled_quantity("p_fus_mw", F(675), "MW", "b", "VERIFIED", "PROVED")
    )
    with pytest.raises(PixelError, match="DOUBLE_COUNT"):
        aggregate_composite(composite)


def test_writer_conflict_rolls_back():
    composite = empty_composite(
        pixel_id="PX", family="tokamak", operating_point={}
    )
    engine = HypergraphEngine(composite)
    first = modeled_quantity("q_sci", F(1000), "1", "writer_a", "VERIFIED", "PROVED")
    assert engine.apply_writes([("core_plasma", first)], writer="writer_a") == "COMMITTED"
    digest_before = engine.composite.children["core_plasma"].state["q_sci"].value
    conflict = modeled_quantity("q_sci", F(10), "1", "writer_b", "VERIFIED", "PROVED")
    status = engine.apply_writes([("core_plasma", conflict)], writer="writer_b")
    assert status == "REJECTED_WRITER_CONFLICT"
    assert engine.composite.children["core_plasma"].state["q_sci"].value == digest_before
    assert engine.composite.children["core_plasma"].state["q_sci"].value == F(1000)


def test_unknown_quantity_helper_is_none():
    q = unknown_quantity("tbr", "1")
    assert q.value is None
    assert q.evidence_label == "UNKNOWN"
