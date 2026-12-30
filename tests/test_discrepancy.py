"""Discrepancy layer: synthetic pairs only; real calibrations stay TODO."""

from __future__ import annotations

from fusion_build.active_learning import recommend_high_fidelity_run
from fusion_build.calibration import CALIBRATION_TODOS
from fusion_build.discrepancy import (
    absolute_bounds,
    discrepancy_for_output,
    kennedy_ohagan_delta,
)
from fusion_build.kernel import STANDING_CONFIGS, plant_power_balance
from fusion_build.rational import to_fraction
from fusion_build.uncertainty import propagate_composite_uncertainty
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


def test_delta_coordinates_are_additive_residuals_on_every_branch():
    uncal = discrepancy_for_output(
        family="tokamak",
        pixel="core_plasma",
        quantity="q_sci",
        value="1000",
        unit="1",
    )
    assert uncal.delta_low == -500.0
    assert uncal.delta_high == 500.0
    assert uncal.to_dict()["delta"]["coordinates"] == "additive_residual"
    bounds = absolute_bounds("1000", uncal.delta_low, uncal.delta_high)
    assert bounds["low"] == 500.0
    assert bounds["high"] == 1500.0
    assert uncal.to_dict()["bounds"] == bounds

    exact = discrepancy_for_output(
        family="tokamak",
        pixel="core_plasma",
        quantity="alpha_heating_fraction",
        value="200/201",
        unit="1",
    )
    assert exact.delta_low == 0.0
    assert exact.delta_high == 0.0
    exact_bounds = absolute_bounds("200/201", exact.delta_low, exact.delta_high)
    assert abs(exact_bounds["low"] - float(to_fraction("200/201"))) < 1e-12
    assert exact_bounds["low"] == exact_bounds["high"]

    fit = kennedy_ohagan_delta([1.0, 2.0, 3.0, 4.0], [1.2, 2.1, 3.3, 4.0], rho=1.0)
    fitted = discrepancy_for_output(
        family="tokamak",
        pixel="balance_of_plant",
        quantity="q_eng",
        value="2.0",
        unit="1",
        fitted={
            **fit,
            "calibration_status": "SYNTHETIC_TEST_ONLY",
            "notes": "SYNTHETIC_TEST_ONLY",
        },
    )
    # Fitted endpoints are residuals, not absolute outputs near 2.0.
    assert fitted.delta_low == fit["delta_low"]
    assert fitted.delta_high == fit["delta_high"]
    assert fitted.delta_low < 1.0
    fitted_bounds = fitted.to_dict()["bounds"]
    assert fitted_bounds["low"] == 2.0 + fitted.delta_low
    assert fitted_bounds["high"] == 2.0 + fitted.delta_high


def test_eta_h_delta_widens_q_eng_band_and_zero_delta_keeps_standing_values():
    result = build_run_result(
        family="tokamak",
        parameters={"p_fus_mw": 675, "q_sci": 1000, "plant_config": "eu_demo_fixed"},
        run_id="run-eta-h-band",
        created_at="2026-12-30T00:00:00Z",
        code_commit="testdeadbeef",
    )
    outputs = result["outputs"]
    discrepancy = result["discrepancy"]
    zero_widths = {
        "q_sci": 0.0,
        "p_fus_mw": 0.0,
        "eta_h": 0.0,
        "m_blanket": 0.0,
        "eta_th": 0.0,
        "f_pump": 0.0,
    }
    zero = propagate_composite_uncertainty(
        family="tokamak",
        outputs=outputs,
        discrepancy=discrepancy,
        plant_config="eu_demo_fixed",
        n=32,
        seed=7,
        half_widths=zero_widths,
    )
    eta_only = propagate_composite_uncertainty(
        family="tokamak",
        outputs=outputs,
        discrepancy=discrepancy,
        plant_config="eu_demo_fixed",
        n=128,
        seed=7,
        half_widths={**zero_widths, "eta_h": 0.15},
    )
    zero_width = zero["interval"]["q_eng"]["high"] - zero["interval"]["q_eng"]["low"]
    eta_width = eta_only["interval"]["q_eng"]["high"] - eta_only["interval"]["q_eng"]["low"]
    assert zero_width == 0.0
    assert eta_width > zero_width
    mc_zero = zero["monte_carlo"]["q_eng"]["high"] - zero["monte_carlo"]["q_eng"]["low"]
    mc_eta = eta_only["monte_carlo"]["q_eng"]["high"] - eta_only["monte_carlo"]["q_eng"]["low"]
    assert mc_zero == 0.0
    assert mc_eta > mc_zero
    assert "eta_h" in eta_only["interval"]["parameters"]
    assert eta_only["interval"]["half_widths"]["eta_h"] == 0.15
    plant = plant_power_balance(to_fraction("675"), to_fraction("1000"), STANDING_CONFIGS["eu_demo_fixed"])
    assert zero["interval"]["q_sci"]["low"] == zero["interval"]["q_sci"]["high"] == float(plant["q_sci"])
    assert abs(zero["interval"]["q_eng"]["low"] - float(plant["q_eng"])) < 1e-12
    assert abs(zero["interval"]["q_eng"]["high"] - float(plant["q_eng"])) < 1e-12
    assert abs(zero["interval"]["q_wall"]["low"] - float(plant["q_wall"])) < 1e-12
    assert abs(zero["monte_carlo"]["q_eng"]["low"] - float(plant["q_eng"])) < 1e-12
    assert abs(zero["monte_carlo"]["q_wall"]["high"] - float(plant["q_wall"])) < 1e-12
    assert result["q_sci"]["value"] == "1000"
    assert result["outputs"]["alpha_heating_fraction"]["value"] == "200/201"
