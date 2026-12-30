import math
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))

#!/usr/bin/env python3
"""Unit tests for the Tier-0 exact-arithmetic VoidCity Fusion Build reference.

Asserts every standing DBE/Q=1000 numerical result from unified.tex, plus
architectural invariants (null-not-zero, single-writer, rollback, deterministic
SHA-256 receipts, and prohibition of AI energy gain credit).
"""

from fractions import Fraction as F
import unittest

import fusion_pixel as fp


class TestStandingDBEResults(unittest.TestCase):
    def test_ignition_minus_half_percent(self):
        f_1000 = fp.alpha_heating_fraction(F(1000))
        self.assertEqual(f_1000, F(200, 201))
        self.assertAlmostEqual(float(f_1000), 0.9950248756, places=6)
        self.assertEqual(fp.alpha_heating_fraction(F(10)), F(2, 3))
        self.assertEqual(fp.alpha_heating_fraction(F(100)), F(20, 21))
        self.assertEqual(fp.alpha_heating_fraction(F(10000)), F(2000, 2001))

    def test_knife_edge_exact_perturbations(self):
        self.assertEqual(fp.knife_edge_sensitivity(F(1000)), F(201))
        # -1% confinement -> Q = 330 exactly
        r_m1 = fp.confinement_perturbation_q(F(1000), F(-1, 100))
        self.assertEqual(r_m1["status"], "HEATED_STEADY_STATE")
        self.assertEqual(r_m1["q_new"], F(330))
        # -0.1% confinement -> Q = 832.5 exactly
        r_m01 = fp.confinement_perturbation_q(F(1000), F(-1, 1000))
        self.assertEqual(r_m01["status"], "HEATED_STEADY_STATE")
        self.assertEqual(r_m01["q_new"], F(1665, 2))
        # +0.5% confinement -> IGNITED (no heated steady state)
        r_p05 = fp.confinement_perturbation_q(F(1000), F(5, 1000))
        self.assertEqual(r_p05["status"], "IGNITED")
        self.assertIsNone(r_p05["q_new"])

    def test_control_precision_f01a(self):
        df_1000 = fp.control_precision_df(F(1000), F(1, 100))
        df_100 = fp.control_precision_df(F(100), F(1, 100))
        self.assertAlmostEqual(float(df_1000), 4.95037e-5, places=8)
        self.assertAlmostEqual(float(df_100), 4.53515e-4, places=8)
        self.assertAlmostEqual(float(df_100 / df_1000), 9.16122, places=3)

    def test_fast_alpha_loss_exact(self):
        # 0.5% fast-alpha loss cuts Q_sci = 1000 to exactly 500
        self.assertEqual(fp.fast_alpha_loss_q(F(1000), F(5, 1000)), F(500))

    def test_helium_ash_factor_f12(self):
        fac = fp.helium_ash_ignition_factor(F(832, 10000))  # 8.32%
        self.assertGreater(float(fac), 1.37)
        self.assertLess(float(fac), 1.385)

    def test_tritium_effective_burn_fraction(self):
        self.assertEqual(fp.effective_tritium_burn_fraction(F(2, 100), F(1)), F(1, 100))

    def test_standing_675mw_q1000_plant_gains(self):
        expected = {
            "eu_demo_fixed": (1.9177, 4.2021),
            "eu_demo_scaled": (2.8067, 6.1501),
            "he_pump_ceiling": (4.5116, 7.6861),
            "helios_fixed": (4.9752, 10.3524),
            "helios_scaled": (6.3579, 13.2294),
        }
        q_engs = []
        q_walls = []
        for key, (exp_qeng, exp_qwall) in expected.items():
            r = fp.plant_power_balance(F(675), F(1000), fp.STANDING_CONFIGS[key])
            self.assertAlmostEqual(float(r["q_eng"]), exp_qeng, places=2, msg=key)
            self.assertAlmostEqual(float(r["q_wall"]), exp_qwall, places=2, msg=key)
            # Unconditional pumping ceiling must hold strictly
            self.assertLessEqual(r["q_eng"], r["q_eng_ceiling"])
            q_engs.append(float(r["q_eng"]))
            q_walls.append(float(r["q_wall"]))
        # Overall published bands: Q_eng 1.9-6.4, Q_wall 4.2-13.2
        self.assertAlmostEqual(min(q_engs), 1.92, places=2)
        self.assertAlmostEqual(max(q_engs), 6.36, places=2)
        self.assertAlmostEqual(min(q_walls), 4.20, places=2)
        self.assertAlmostEqual(max(q_walls), 13.23, places=2)

    def test_q_eng_1000_impossibility_bounds_exact_arc_m(self):
        # Exact derived ARC_M = 2822/2100 (~1.34381), eta_th = 0.46, eta_H = 0.40:
        f_pump_sup, q_sci_min = fp.min_q_sci_for_target_q_eng(
            F(1000), fp.ARC_M, fp.ARC_ETA_TH, fp.KEMBLETON_ETA_H
        )
        self.assertEqual(f_pump_sup, F(46, 100000))  # exact 0.046% (< 0.05%)
        self.assertAlmostEqual(float(q_sci_min), 4261.631116769072, places=9)
        self.assertEqual(math.ceil(q_sci_min), 4262)

    def test_q_eng_1000_impossibility_bounds_paper_rounded_m_1_34(self):
        # Paper Phase 7 restatement uses rounded M = 1.34, eta_th = 0.46, eta_H = 0.40:
        # thermal_mult = 4/5 * 1.34 + 1/5 = 1.272 -> Q_sci >= 4271.84167... -> ceil = 4,272
        f_pump_sup, q_sci_min = fp.min_q_sci_for_target_q_eng(
            F(1000), F(134, 100), fp.ARC_ETA_TH, fp.KEMBLETON_ETA_H
        )
        self.assertEqual(f_pump_sup, F(46, 100000))
        self.assertAlmostEqual(float(q_sci_min), 4271.841673502871, places=9)
        self.assertEqual(math.ceil(q_sci_min), 4272)

    def test_fleet_mediant_bound_f08(self):
        # Heterogeneous fleet (Q=1000 + Q=10) cannot beat best node
        res = fp.fleet_aggregate_q([(F(675), F(675, 1000)), (F(100), F(10))])
        self.assertTrue(res["within_mediant_bounds"])
        self.assertTrue(res["strictly_below_best_when_heterogeneous"])
        self.assertLess(res["q_fleet"], F(1000))
        self.assertGreater(res["q_fleet"], F(10))


class TestPixelInvariants(unittest.TestCase):
    def test_null_not_zero_for_absent_models(self):
        px = fp.make_fusion_pixel(
            "PX-TOK-675", "tokamak", F(675), F(1000), fp.STANDING_CONFIGS["eu_demo_fixed"],
            major_radius_m=F(67, 10),
        )
        self.assertIsNone(px["channels"]["edge_divertor"]["q_peak_mw_m2"])
        self.assertIsNone(px["channels"]["blanket_neutronics"]["tbr"])
        self.assertIsNone(px["channels"]["tritium_cycle"]["startup_inventory_kg"])

    def test_single_writer_and_rollback(self):
        px = fp.make_fusion_pixel(
            "PX-TOK-675", "tokamak", F(675), F(1000), fp.STANDING_CONFIGS["eu_demo_fixed"],
            major_radius_m=F(67, 10),
        )
        orig_digest = px["receipt_sha256"]
        # Conflicting writer rejected, state untouched
        status, out = fp.apply_writer_update(px, "core_plasma", "rogue_writer", {"q_sci": "9999"})
        self.assertEqual(status, "REJECTED_WRITER_CONFLICT")
        self.assertEqual(out["receipt_sha256"], orig_digest)
        self.assertEqual(out["channels"]["core_plasma"]["q_sci"], "1000")

        # AI energy gain credit rejected
        status2, out2 = fp.apply_writer_update(
            px, "voidcity_export_envelope", "tier0_exact_kernel", {"ai_energy_gain_credit": "10"}
        )
        self.assertEqual(status2, "REJECTED_AI_ENERGY_CREDIT")
        self.assertEqual(out2["receipt_sha256"], orig_digest)

    def test_deterministic_replay(self):
        px1 = fp.make_fusion_pixel(
            "PX-TOK-675", "tokamak", F(675), F(1000), fp.STANDING_CONFIGS["helios_scaled"],
            major_radius_m=F(67, 10),
        )
        px2 = fp.make_fusion_pixel(
            "PX-TOK-675", "tokamak", F(675), F(1000), fp.STANDING_CONFIGS["helios_scaled"],
            major_radius_m=F(67, 10),
        )
        self.assertEqual(px1["receipt_sha256"], px2["receipt_sha256"])


if __name__ == "__main__":
    unittest.main()
