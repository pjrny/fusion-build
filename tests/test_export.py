"""Four platform exports carry identical headline numbers and receipt hash."""

from __future__ import annotations

from pathlib import Path

from fusion_build.export import export_all, load_export_numbers
from fusion_build.result import build_run_result
from fusion_build.schema import validate_run_result


def test_four_exports_identical_numbers_and_receipt(tmp_path: Path):
    result = build_run_result(
        family="tokamak",
        parameters={"p_fus_mw": 675, "q_sci": 1000, "plant_config": "eu_demo_fixed"},
        run_id="run-export-parity",
        created_at="2026-12-30T00:00:00Z",
        code_commit="testdeadbeef",
    )
    validate_run_result(result)
    export_all(result, root=tmp_path)
    numbers = load_export_numbers(tmp_path, result["run_id"])
    platforms = list(numbers.values())
    first = platforms[0]
    for other in platforms[1:]:
        assert other == first
    assert first["receipt_sha256"] == result["receipt_sha256"]
    assert first["q_sci"] == "1000"
    assert first["q_eng"] is not None
    assert first["q_wall"] is not None
    assert first["q_sci"] != first["q_eng"]


def test_disabled_family_exports_null_gains(tmp_path: Path):
    result = build_run_result(
        family="frc",
        parameters={},
        run_id="run-frc-stub",
        created_at="2026-12-30T00:00:00Z",
        code_commit="testdeadbeef",
    )
    assert result["status"] == "DISABLED_UNTIL_VALIDATED"
    assert result["q_sci"]["value"] is None
    assert result["q_eng"]["value"] is None
    assert result["q_wall"]["value"] is None
    export_all(result, root=tmp_path)
    numbers = load_export_numbers(tmp_path, result["run_id"])
    assert numbers["github"]["q_sci"] is None
    assert numbers["supabase"]["q_eng"] is None
    assert numbers["huggingface"]["q_wall"] is None
