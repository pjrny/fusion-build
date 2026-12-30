"""CLI equivalent of the headless workbench API.

Examples:
  python -m fusion_build.workbench families
  python -m fusion_build.workbench packs
  python -m fusion_build.workbench run --family tokamak --p-fus-mw 675 --q-sci 1000
  python -m fusion_build.workbench result --run-id RUN
  python -m fusion_build.workbench sensitivity --run-id RUN
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, Optional

from fusion_build.composites import all_composite_definitions, composite_definition
from fusion_build.families import list_family_status
from fusion_build.result import build_run_result
from fusion_build.tools import load_tools

DEFAULT_STORE = Path(".fusion_build_workbench_runs.json")


def _load_store(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _save_store(path: Path, data: Dict[str, Any]) -> None:
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def cmd_families(_: argparse.Namespace) -> Dict[str, Any]:
    packs = list_family_status()
    return {
        "count": len(packs),
        "families": [
            {
                "slug": slug,
                "id": pack["id"],
                "name": pack["name"],
                "maturity": pack["maturity"],
                "enabled": pack["enabled"],
                "status": pack["status"],
                "tool_count": pack["tool_count"],
            }
            for slug, pack in packs.items()
        ],
    }


def cmd_packs(args: argparse.Namespace) -> Dict[str, Any]:
    if args.family:
        return composite_definition(args.family).to_dict()
    return {"count": 10, "packs": [d.to_dict() for d in all_composite_definitions()]}


def cmd_tools(_: argparse.Namespace) -> Dict[str, Any]:
    tools = [tool.to_dict() for tool in load_tools()]
    return {"count": len(tools), "tools": tools}


def cmd_run(args: argparse.Namespace) -> Dict[str, Any]:
    parameters: Dict[str, Any] = {}
    if args.p_fus_mw is not None:
        parameters["p_fus_mw"] = args.p_fus_mw
    if args.q_sci is not None:
        parameters["q_sci"] = args.q_sci
    if args.plant_config is not None:
        parameters["plant_config"] = args.plant_config
    result = build_run_result(
        family=args.family,
        parameters=parameters,
        run_id=args.run_id,
        created_at=args.created_at,
        code_commit=args.code_commit,
    )
    store_path = Path(args.store)
    store = _load_store(store_path)
    store[result["run_id"]] = result
    _save_store(store_path, store)
    return result


def cmd_result(args: argparse.Namespace) -> Dict[str, Any]:
    store = _load_store(Path(args.store))
    result = store.get(args.run_id)
    if result is None:
        raise KeyError(f"Unknown run {args.run_id}")
    return result


def cmd_sensitivity(args: argparse.Namespace) -> Dict[str, Any]:
    result = cmd_result(args)
    return {
        "run_id": result["run_id"],
        "q_sci": result["q_sci"],
        "q_eng": result["q_eng"],
        "q_wall": result["q_wall"],
        "sensitivity": result["sensitivity"],
        "discrepancy_gains": result["discrepancy"]["gains"],
        "calibration_status": result["calibration_status"],
        "active_learning": result["active_learning"],
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Fusion Build headless workbench CLI")
    parser.add_argument("--store", default=str(DEFAULT_STORE), help="Local run store (no network)")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("families", help="List family packs")
    packs = sub.add_parser("packs", help="List composite reactor definitions")
    packs.add_argument("--family", default=None)
    sub.add_parser("tools", help="List the 146 typed registry tools")

    run = sub.add_parser("run", help="Run a composite with parameters")
    run.add_argument("--family", default="tokamak")
    run.add_argument("--p-fus-mw", dest="p_fus_mw", default=None)
    run.add_argument("--q-sci", dest="q_sci", default=None)
    run.add_argument("--plant-config", dest="plant_config", default=None)
    run.add_argument("--run-id", dest="run_id", default=None)
    run.add_argument("--created-at", dest="created_at", default=None)
    run.add_argument("--code-commit", dest="code_commit", default=None)

    result = sub.add_parser("result", help="Get a stored result with deltas")
    result.add_argument("--run-id", required=True)

    sens = sub.add_parser("sensitivity", help="Get sensitivity ranks for a stored run")
    sens.add_argument("--run-id", required=True)
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    handlers = {
        "families": cmd_families,
        "packs": cmd_packs,
        "tools": cmd_tools,
        "run": cmd_run,
        "result": cmd_result,
        "sensitivity": cmd_sensitivity,
    }
    try:
        payload = handlers[args.command](args)
    except (KeyError, ValueError) as exc:
        print(json.dumps({"status": "REJECTED", "reason": str(exc)}), file=sys.stderr)
        return 2
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
