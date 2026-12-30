"""Generate the committed first set of Tier-0 tokamak results."""

from __future__ import annotations

import json
from pathlib import Path

from fusion_build.export import export_all
from fusion_build.kernel import STANDING_CONFIGS, plant_power_balance
from fusion_build.rational import frac_str
from fusion_build.result import build_run_result
from fusion_build.registry import load_families
from fractions import Fraction as F

REPO_ROOT = Path(__file__).resolve().parent.parent
CREATED_AT = "2026-12-30T00:00:00Z"


def _code_commit() -> str:
    # Pin a stable label for committed fixtures so receipts stay comparable
    # across clones. Live CLI runs still record the real git commit.
    return "p0-tier0-fixture"


def generate() -> None:
    results_dir = REPO_ROOT / "results"
    results_dir.mkdir(parents=True, exist_ok=True)

    index = {
        "schema": "fusion-build-results-index/0.1",
        "created_at": CREATED_AT,
        "runs": [],
        "standing_675mw_q1000": {},
        "q_sci_ledger": [],
        "families": [pack.to_dict() for pack in load_families()],
        "notes": (
            "Tier-0 0-D algebraic ledgers. Not a validated reactor design. "
            "Q_sci, Q_eng, and Q_wall are reported separately."
        ),
    }

    # Standing 675 MW, Q_sci=1000 point for every plant config.
    for key in STANDING_CONFIGS:
        run_id = f"tokamak-675mw-q1000-{key}"
        result = build_run_result(
            family="tokamak",
            parameters={
                "p_fus_mw": 675,
                "q_sci": 1000,
                "plant_config": key,
                "pixel_id": f"PX-TOK-675-{key}",
            },
            run_id=run_id,
            created_at=CREATED_AT,
            code_commit=_code_commit(),
        )
        export_all(result, root=REPO_ROOT)
        plant = plant_power_balance(F(675), F(1000), STANDING_CONFIGS[key])
        index["standing_675mw_q1000"][key] = {
            "run_id": run_id,
            "config": STANDING_CONFIGS[key].name,
            "q_sci": frac_str(plant["q_sci"]),
            "q_eng": frac_str(plant["q_eng"]),
            "q_wall": frac_str(plant["q_wall"]),
            "q_eng_rounded": round(float(plant["q_eng"]), 4),
            "q_wall_rounded": round(float(plant["q_wall"]), 4),
            "receipt_sha256": result["receipt_sha256"],
            "evidence_label": result["evidence_label"],
        }
        index["runs"].append(run_id)

    # Q_sci ledger at 10 / 100 / 1000 / 10000, EU-DEMO-like fixed loads.
    # Q=1000 reuses the standing eu_demo_fixed run so receipts stay unique.
    for q in (10, 100, 1000, 10000):
        if q == 1000:
            run_id = "tokamak-675mw-q1000-eu_demo_fixed"
            result = json.loads((results_dir / f"{run_id}.json").read_text(encoding="utf-8"))
        else:
            run_id = f"tokamak-675mw-q{q}-eu_demo_fixed"
            result = build_run_result(
                family="tokamak",
                parameters={
                    "p_fus_mw": 675,
                    "q_sci": q,
                    "plant_config": "eu_demo_fixed",
                    "pixel_id": f"PX-TOK-675-Q{q}",
                },
                run_id=run_id,
                created_at=CREATED_AT,
                code_commit=_code_commit(),
            )
            export_all(result, root=REPO_ROOT)
        index["q_sci_ledger"].append(
            {
                "run_id": run_id,
                "q_sci": result["q_sci"]["value"],
                "q_eng": result["q_eng"]["value"],
                "q_wall": result["q_wall"]["value"],
                "alpha_heating_fraction": result["outputs"]["alpha_heating_fraction"]["value"],
                "receipt_sha256": result["receipt_sha256"],
            }
        )
        if run_id not in index["runs"]:
            index["runs"].append(run_id)

    (results_dir / "index.json").write_text(
        json.dumps(index, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    generate()
