"""CLI: python -m fusion_build.run --request req.json"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from fusion_build.export import export_all
from fusion_build.hub import DedupeStore, HubError, handle_request, load_request


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run a local fusion-build request")
    parser.add_argument("--request", required=True, help="Path to request JSON")
    parser.add_argument("--out", default="results", help="Output directory for envelopes")
    parser.add_argument(
        "--store",
        default=".fusion_build_dedupe.json",
        help="Local idempotency store (no network)",
    )
    parser.add_argument(
        "--export",
        action="store_true",
        help="Also write GitHub/Supabase/HF/hub export artifacts",
    )
    args = parser.parse_args(argv)

    try:
        request = load_request(Path(args.request))
        store = DedupeStore(Path(args.store))
        ack, result, hub_result = handle_request(request, store)
    except (HubError, ValueError, OSError) as exc:
        print(json.dumps({"status": "REJECTED", "reason": str(exc)}), file=sys.stderr)
        return 2

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    ack_path = out_dir / f"{request['request_id']}.ack.json"
    result_path = out_dir / f"{request['request_id']}.result.json"
    hub_path = out_dir / f"{request['request_id']}.hub.json"
    ack_path.write_text(json.dumps(ack, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    result_path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    hub_path.write_text(json.dumps(hub_result, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    if args.export:
        export_all(result)

    print(
        json.dumps(
            {
                "status": result["status"],
                "ack": str(ack_path),
                "result": str(result_path),
                "hub_result": str(hub_path),
                "receipt_sha256": result["receipt_sha256"],
                "q_sci": result["q_sci"]["value"],
                "q_eng": result["q_eng"]["value"],
                "q_wall": result["q_wall"]["value"],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
