"""Named calibration sources. Real datasets are referenced, never vendored.

No residual, bias, or fitted delta in this module is taken from a real shot
or a published high-fidelity run. Those entries stay TODO until an operator
ingests the named source. Synthetic pairs live only in tests.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

# Evidence kinds used by the Kennedy-O'Hagan discrepancy layer.
EVIDENCE_KINDS = (
    "higher_fidelity_simulation",
    "real_shot_data",
    "published_experimental",
    "exact_identity",
    "uncalibrated_prior",
    "synthetic_test_only",
)

CALIBRATION_STATUSES = (
    "EXACT_IDENTITY",
    "UNVALIDATED",
    "TODO",
    "SYNTHETIC_TEST_ONLY",
    "CALIBRATED",
)


def _todo(
    *,
    cal_id: str,
    family: str,
    pixel: str,
    quantity: str,
    evidence_kind: str,
    source_name: str,
    source_id: Optional[str],
    citation: str,
    url: Optional[str],
    notes: str,
) -> Dict[str, Any]:
    return {
        "id": cal_id,
        "family": family,
        "pixel": pixel,
        "quantity": quantity,
        "evidence_kind": evidence_kind,
        "source_name": source_name,
        "source_id": source_id,
        "citation": citation,
        "url": url,
        "vendored": False,
        "status": "TODO",
        "n_evidence": 0,
        "fitted_delta": None,
        "notes": notes,
    }


CALIBRATION_TODOS: List[Dict[str, Any]] = [
    _todo(
        cal_id="CAL-TOK-FEC-QSCI",
        family="tokamak",
        pixel="core_plasma",
        quantity="q_sci",
        evidence_kind="real_shot_data",
        source_name="Fusion Equilibrium Challenge",
        source_id="FREG-130",
        citation="Harmonized multi-machine fusion equilibrium benchmark: 9,121 DIII-D and MAST shots (98 GB) in Parquet",
        url="https://fusion-equilibrium-challenge.sophelio.io/data/",
        notes="Referenced source only. The 9,121-shot dataset is not vendored in this repository.",
    ),
    _todo(
        cal_id="CAL-TOK-FAIR-MAST",
        family="spherical_tokamak",
        pixel="core_plasma",
        quantity="q_sci",
        evidence_kind="real_shot_data",
        source_name="FAIR-MAST",
        source_id="FREG-112",
        citation="FAIR-MAST experimental shot archive (MAST). Shared ancestry with TokaMark must stay flagged.",
        url=None,
        notes="Referenced source only. Not vendored.",
    ),
    _todo(
        cal_id="CAL-TOK-TCV-X21",
        family="tokamak",
        pixel="exhaust_divertor",
        quantity="q_peak_mw_m2",
        evidence_kind="real_shot_data",
        source_name="TCV-X21",
        source_id="FREG-116",
        citation="TCV-X21 edge/divertor benchmark dataset",
        url=None,
        notes="Referenced source only. Divertor heat flux remains unmodeled at Tier 0.",
    ),
    _todo(
        cal_id="CAL-TOK-TORAX-PUBLISHED",
        family="tokamak",
        pixel="core_plasma",
        quantity="q_sci",
        evidence_kind="higher_fidelity_simulation",
        source_name="TORAX published runs",
        source_id="FREG-001",
        citation="Reuse published TORAX scenario runs where available; do not invent residuals.",
        url="https://github.com/google-deepmind/torax",
        notes="TODO: ingest published TORAX outputs as higher-fidelity pairs. Solver stays disabled.",
    ),
    _todo(
        cal_id="CAL-TOK-PROCESS-PUBLISHED",
        family="tokamak",
        pixel="balance_of_plant",
        quantity="q_eng",
        evidence_kind="higher_fidelity_simulation",
        source_name="PROCESS published plant studies",
        source_id="FREG-076",
        citation="Reuse published PROCESS plant-balance runs where available.",
        url=None,
        notes="TODO: ingest published PROCESS ledgers. Do not treat Tier-0 standing numbers as calibrated.",
    ),
    _todo(
        cal_id="CAL-STEL-W7X",
        family="stellarator",
        pixel="core_plasma",
        quantity="q_sci",
        evidence_kind="published_experimental",
        source_name="W7-X published benchmarks",
        source_id=None,
        citation="W7-X published experimental and equilibrium benchmarks",
        url=None,
        notes="TODO: named published source. No numbers ingested.",
    ),
    _todo(
        cal_id="CAL-FRC-LITERATURE",
        family="frc",
        pixel="core_plasma",
        quantity="q_sci",
        evidence_kind="published_experimental",
        source_name="FRC literature scaling",
        source_id=None,
        citation="Published FRC experimental results; no mature open whole-device simulator.",
        url=None,
        notes="Family has no mature simulator. Delta stays wide and UNVALIDATED.",
    ),
    _todo(
        cal_id="CAL-MTF-LITERATURE",
        family="mtf",
        pixel="core_plasma",
        quantity="q_sci",
        evidence_kind="published_experimental",
        source_name="MTF literature",
        source_id=None,
        citation="Published magnetized-target experimental results; no mature open MTF simulator.",
        url=None,
        notes="Family has no mature simulator. Delta stays wide and UNVALIDATED.",
    ),
    _todo(
        cal_id="CAL-ZP-DPF-LITERATURE",
        family="z_pinch_dpf",
        pixel="core_plasma",
        quantity="q_sci",
        evidence_kind="published_experimental",
        source_name="Z-pinch / DPF published experimental results",
        source_id=None,
        citation="Published pulsed-power experimental results (Z-pinch, DPF).",
        url=None,
        notes="Pulsed-power family. Delta stays wide and UNVALIDATED.",
    ),
    _todo(
        cal_id="CAL-FUSOR-YIELD",
        family="fusor_iec",
        pixel="core_plasma",
        quantity="q_sci",
        evidence_kind="published_experimental",
        source_name="Benchtop fusor neutron-yield literature",
        source_id=None,
        citation="Published IEC/fusor neutron-yield measurements. Q << 1 regime.",
        url=None,
        notes="Educational/neutron-source family. Delta stays wide and UNVALIDATED.",
    ),
    _todo(
        cal_id="CAL-MIRROR-TMX",
        family="mirror",
        pixel="balance_of_plant",
        quantity="q_eng",
        evidence_kind="published_experimental",
        source_name="TMX / WHAM published mirror results",
        source_id="FREG-101",
        citation="Plasma direct converter (TMX experiment) and WHAM / TMX-U literature.",
        url=None,
        notes="TODO: named published source. Direct-converter efficiency stays conditional.",
    ),
    _todo(
        cal_id="CAL-ICF-NIF",
        family="laser_icf",
        pixel="core_plasma",
        quantity="q_sci",
        evidence_kind="published_experimental",
        source_name="NIF target-physics publications",
        source_id=None,
        citation="NIF published target gain is not wall-plug Q_eng.",
        url=None,
        notes="TODO: keep target gain separate from plant Q_eng. No numbers ingested.",
    ),
]


def todos_for_family(family: str) -> List[Dict[str, Any]]:
    return [dict(item) for item in CALIBRATION_TODOS if item["family"] == family]


def todo_for(family: str, pixel: str, quantity: str) -> Optional[Dict[str, Any]]:
    for item in CALIBRATION_TODOS:
        if item["family"] == family and item["pixel"] == pixel and item["quantity"] == quantity:
            return dict(item)
    for item in CALIBRATION_TODOS:
        if item["family"] == family and item["pixel"] == pixel:
            return dict(item)
    family_todos = todos_for_family(family)
    return dict(family_todos[0]) if family_todos else None


def default_evidence_source(family: str, pixel: str, quantity: str) -> Dict[str, Any]:
    todo = todo_for(family, pixel, quantity)
    if todo is None:
        return {
            "kind": "uncalibrated_prior",
            "name": "no named calibration source",
            "source_id": None,
            "citation": None,
            "url": None,
            "vendored": False,
            "status": "TODO",
        }
    return {
        "kind": todo["evidence_kind"],
        "name": todo["source_name"],
        "source_id": todo["source_id"],
        "citation": todo["citation"],
        "url": todo["url"],
        "vendored": False,
        "status": "TODO",
        "calibration_id": todo["id"],
    }
