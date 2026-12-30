"""Discrepancy layer: synthetic pairs only; real calibrations stay TODO."""

from __future__ import annotations

from fusion_build.active_learning import recommend_high_fidelity_run
from fusion_build.calibration import CALIBRATION_TODOS
from fusion_build.discrepancy import kennedy_ohagan_delta
from fusion_build.multifidelity import apply_multifidelity_correction
from fusion_build.result import build_run_result
from fusion_build.schema import validate_run_result


def test_kennedy_ohagan_on_labelled_synthetic_pairs():
    # SYNTHETIC_TEST_ONLY: invented pairs for machinery tests, not real shots.
    model = [1.0, 2.0, 3.0, 4.0]
    observed = [1.2, 2.1, 3.3, 4.0]
    fit = kennedy_ohagan_delta(model, observed, rho=1.0)
    assert fit["n"] == 4
    assert fit["method"] == "kennedy_ohagan_additive"
    assert fit["delta_half_width"] > 0
    assert abs(fit["mean"] - 0.15) < 1e-12


def test_real_calibrations_are_todo_and_not_vendored():
    assert CALIBRATION_TODOS
    fec = next(item for item in CALIBRATION_TODOS if item["id"] == "CAL-TOK-FEC-QSCI")
    assert fec["status"] == "TODO"
    assert fec["vendored"] is False
    assert fec["fitted_delta"] is None
    assert fec["n_evidence"] == 0
    assert "9,121" in fec["citation"]
    assert "DIII-D" in fec["citation"]
    assert "MAST" in fec["citation"]
    for item in CALIBRATION_TODOS:
        assert item["status"] == "TODO"
        assert item["vendored"] is False
        assert item["fitted_delta"] is None


def test_tokamak_run_carries_delta_and_separate_gains():
    result = build_run_result(
        family="tokamak",
        parameters={"p_fus_mw": 675, "q_sci": 1000, "plant_config": "eu_demo_fixed"},
        run_id="run-delta-tokamak",
        created_at="2026-12-30T00:00:00Z",
        code_commit="testdeadbeef",
    )
    validate_run_result(result)
    assert result["q_sci"]["value"] == "1000"
    assert result["outputs"]["alpha_heating_fraction"]["value"] == "200/201"
    assert result["q_sci"]["value"] != result["q_eng"]["value"]
    assert result["q_eng"]["value"] != result["q_wall"]["value"]
    disc = result["discrepancy"]
    assert disc["calibration_status"] == "UNVALIDATED"
    for gain in ("q_sci", "q_eng", "q_wall"):
        band = disc["gains"][gain]
        assert band["value"] == result[gain]["value"]
        assert band["delta"]["half_width"] is not None
        assert band["evidence_source"]["vendored"] is False
        assert band["calibration_status"] in {"UNVALIDATED", "EXACT_IDENTITY"}
        assert band["sensitivity_rank"] is not None
    assert disc["gains"]["q_sci"]["delta"]["half_width"] > 0
    assert result["outputs"]["tbr"]["value"] is None
    assert disc["quantities"]["tbr"]["delta"]["half_width"] is None
    assert result["uncertainty"]["monte_carlo"]["n"] == 256
    assert result["uncertainty"]["interval"]["q_eng"]["low"] is not None
    assert result["sensitivity"]["dominant_pixel"]["q_eng"]
    assert result["active_learning"]["recommended_pixel"]
    assert result["multifidelity"]["status"] == "TODO"
    assert result["multifidelity"]["corrected"] is None
    fec_todo = next(
        item for item in disc["calibration_todos"] if item["id"] == "CAL-TOK-FEC-QSCI"
    )
    assert fec_todo["status"] == "TODO"


def test_disabled_family_delta_stays_unvalidated_and_null():
    result = build_run_result(
        family="frc",
        parameters={},
        run_id="run-delta-frc",
        created_at="2026-12-30T00:00:00Z",
        code_commit="testdeadbeef",
    )
    assert result["status"] == "DISABLED_UNTIL_VALIDATED"
    assert result["q_sci"]["value"] is None
    assert result["discrepancy"]["gains"]["q_sci"]["value"] is None
    assert result["discrepancy"]["gains"]["q_sci"]["delta"]["half_width"] is None
    assert result["calibration_status"] == "UNVALIDATED"
    assert result["pixel_graph"]["children"]["core_plasma"]["state"]["q_sci"]["value"] is None


def test_multifidelity_hook_synthetic_only():
    unfitted = apply_multifidelity_correction(low_fidelity=1.92, high_fidelity=None)
    assert unfitted["status"] == "TODO"
    assert unfitted["corrected"] is None
    additive = apply_multifidelity_correction(
        low_fidelity=2.0, high_fidelity=2.5, mode="additive", synthetic=True
    )
    assert additive["status"] == "SYNTHETIC_TEST_ONLY"
    assert additive["delta"] == 0.5
    cok = apply_multifidelity_correction(
        low_fidelity=2.0,
        mode="co_kriging",
        paired_low=[1.0, 2.0, 3.0],
        paired_high=[1.1, 2.2, 3.3],
        synthetic=True,
    )
    assert cok["fitted"] is True
    assert cok["status"] == "SYNTHETIC_TEST_ONLY"


def test_active_learning_recommends_without_running_solvers():
    result = build_run_result(
        family="tokamak",
        parameters={"p_fus_mw": 675, "q_sci": 1000, "plant_config": "eu_demo_fixed"},
        run_id="run-al",
        created_at="2026-12-30T00:00:00Z",
        code_commit="testdeadbeef",
    )
    rec = recommend_high_fidelity_run(
        family="tokamak",
        sensitivity=result["sensitivity"],
        discrepancy=result["discrepancy"],
    )
    assert rec["status"] == "TODO"
    assert rec["recommended_pixel"]
    assert rec["recommended_source"]["vendored"] is False
