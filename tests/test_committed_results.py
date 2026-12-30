"""Committed results must match the exact kernel and stay internally consistent."""

from __future__ import annotations

import json
from fractions import Fraction as F
from pathlib import Path

from fusion_build.kernel import STANDING_CONFIGS, plant_power_balance

ROOT = Path(__file__).resolve().parent.parent


def test_committed_standing_numbers_match_kernel():
    index = json.loads((ROOT / "results" / "index.json").read_text(encoding="utf-8"))
    expected_rounded = {
        "eu_demo_fixed": (1.9177, 4.2021),
        "eu_demo_scaled": (2.8067, 6.1501),
        "he_pump_ceiling": (4.5116, 7.6861),
        "helios_fixed": (4.9752, 10.3524),
        "helios_scaled": (6.3579, 13.2294),
    }
    for key, (qeng, qwall) in expected_rounded.items():
        row = index["standing_675mw_q1000"][key]
        plant = plant_power_balance(F(675), F(1000), STANDING_CONFIGS[key])
        assert row["q_sci"] == "1000"
        assert row["q_eng"] == (
            str(plant["q_eng"].numerator)
            if plant["q_eng"].denominator == 1
            else f"{plant['q_eng'].numerator}/{plant['q_eng'].denominator}"
        )
        assert row["q_eng_rounded"] == qeng
        assert row["q_wall_rounded"] == qwall
        run = json.loads((ROOT / "results" / f"{row['run_id']}.json").read_text(encoding="utf-8"))
        assert run["receipt_sha256"] == row["receipt_sha256"]
        assert run["q_sci"]["value"] != run["q_eng"]["value"]


def test_q_sci_ledger_receipts_are_unique_and_present():
    index = json.loads((ROOT / "results" / "index.json").read_text(encoding="utf-8"))
    receipts = [row["receipt_sha256"] for row in index["q_sci_ledger"]]
    assert len(receipts) == len(set(receipts))
    q1000 = next(row for row in index["q_sci_ledger"] if row["q_sci"] == "1000")
    standing = index["standing_675mw_q1000"]["eu_demo_fixed"]
    assert q1000["receipt_sha256"] == standing["receipt_sha256"]
    assert q1000["alpha_heating_fraction"] == "200/201"
