"""Package-level standing DBE numbers. Exact rationals, never mixed gains."""

from __future__ import annotations

import math
from fractions import Fraction as F

from fusion_build import kernel as fp


def test_alpha_heating_fraction_q1000():
    assert fp.alpha_heating_fraction(F(1000)) == F(200, 201)


def test_knife_edge_factor_and_confinement_perturbations():
    assert fp.knife_edge_sensitivity(F(1000)) == F(201)
    r_m1 = fp.confinement_perturbation_q(F(1000), F(-1, 100))
    assert r_m1["q_new"] == F(330)
    r_m01 = fp.confinement_perturbation_q(F(1000), F(-1, 1000))
    assert r_m01["q_new"] == F(1665, 2)
    r_p05 = fp.confinement_perturbation_q(F(1000), F(5, 1000))
    assert r_p05["status"] == "IGNITED"
    assert r_p05["q_new"] is None


def test_fast_alpha_loss_halves_q():
    assert fp.fast_alpha_loss_q(F(1000), F(5, 1000)) == F(500)


def test_standing_q_eng_and_q_wall_at_675mw():
    expected = {
        "eu_demo_fixed": (1.9177, 4.2021),
        "eu_demo_scaled": (2.8067, 6.1501),
        "he_pump_ceiling": (4.5116, 7.6861),
        "helios_fixed": (4.9752, 10.3524),
        "helios_scaled": (6.3579, 13.2294),
    }
    q_walls = []
    for key, (exp_qeng, exp_qwall) in expected.items():
        r = fp.plant_power_balance(F(675), F(1000), fp.STANDING_CONFIGS[key])
        assert round(float(r["q_eng"]), 4) == exp_qeng
        assert round(float(r["q_wall"]), 4) == exp_qwall
        q_walls.append(float(r["q_wall"]))
        # Gains stay separate typed fields.
        assert r["q_sci"] == F(1000)
        assert r["q_eng"] != r["q_sci"]
        assert r["q_wall"] != r["q_eng"]
    assert round(min(q_walls), 4) == 4.2021
    assert round(max(q_walls), 4) == 13.2294


def test_q_eng_1000_bounds():
    f_pump_sup, q_sci_min = fp.min_q_sci_for_target_q_eng(
        F(1000), fp.ARC_M, fp.ARC_ETA_TH, fp.KEMBLETON_ETA_H
    )
    assert f_pump_sup == fp.ARC_ETA_TH / F(1000)
    assert math.ceil(q_sci_min) == 4262
    _, q_sci_min_rounded = fp.min_q_sci_for_target_q_eng(
        F(1000), F(134, 100), fp.ARC_ETA_TH, fp.KEMBLETON_ETA_H
    )
    assert math.ceil(q_sci_min_rounded) == 4272


def test_fleet_mediant_cannot_beat_best_node():
    res = fp.fleet_aggregate_q([(F(675), F(675, 1000)), (F(100), F(10))])
    assert res["within_mediant_bounds"]
    assert res["q_fleet"] < F(1000)
    assert res["strictly_below_best_when_heterogeneous"]


def test_absent_model_is_none_never_zero():
    px = fp.make_fusion_pixel(
        "PX-TOK-675",
        "tokamak",
        F(675),
        F(1000),
        fp.STANDING_CONFIGS["eu_demo_fixed"],
    )
    assert px["channels"]["edge_divertor"]["q_peak_mw_m2"] is None
    assert px["channels"]["blanket_neutronics"]["tbr"] is None
    assert px["channels"]["voidcity_export_envelope"]["ai_energy_gain_credit"] == "0"
