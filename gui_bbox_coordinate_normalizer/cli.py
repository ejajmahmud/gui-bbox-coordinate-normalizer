"""CLI entrypoint for gui-bbox-coordinate-normalizer."""
import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from .core import CoordinateError, audit_grounding_payload


def _demo_payload() -> Dict[str, Any]:
    return {
        "monitor": {
            "id": "display-right-hidpi",
            "x_offset": 1920,
            "y_offset": 0,
            "logical_width": 1440,
            "logical_height": 900,
            "dpr": 2.0,
        },
        "source_space": "norm_1000",
        "target_space": "virtual_desktop",
        "clamp": True,
        "round_ints": True,
        "boxes": [
            {"label": "submit_btn", "x1": 450, "y1": 800, "x2": 550, "y2": 860},
            {"label": "edge_tooltip", "x1": -20, "y1": 100, "x2": 120, "y2": 200},
        ],
        "points": [{"label": "nav_icon", "x": 500, "y": 50}],
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="gui-bbox-coordinate-normalizer",
        description="Normalize and clamp GUI bounding boxes and click points across VLM and OS display spaces.",
    )
    parser.add_argument("--demo", action="store_true", help="Run built-in multi-monitor coordinate demo")
    parser.add_argument("--input", type=str, help="Path to JSON grounding payload")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args(argv)

    if args.demo:
        report = audit_grounding_payload(_demo_payload())
        if args.json:
            print(json.dumps(report.to_dict(), indent=2))
        else:
            print(
                f"monitor={report.monitor_id} {report.source_space}->{report.target_space} "
                f"boxes={len(report.converted_boxes)} points={len(report.converted_points)} clamped={report.clamped_count}"
            )
        return 0

    if not args.input:
        parser.error("Provide --input <path> or --demo")

    try:
        payload = json.loads(Path(args.input).read_text(encoding="utf-8"))
        report = audit_grounding_payload(payload)
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError, CoordinateError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print(
            f"monitor={report.monitor_id} {report.source_space}->{report.target_space} "
            f"boxes={len(report.converted_boxes)} points={len(report.converted_points)} clamped={report.clamped_count}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
