"""CLI for DataPulse Profiler."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from .profiler import detect_drift, profile_csv, render_markdown_report, validate_contract


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="datapulse", description="Data Quality Profiler, Contract Validator & Drift Detector")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_prof = sub.add_parser("profile", help="Profile a CSV dataset")
    p_prof.add_argument("csv_path", type=Path)
    p_prof.add_argument("--format", choices=["json", "markdown"], default="markdown")

    p_val = sub.add_parser("validate", help="Validate CSV against a JSON data contract")
    p_val.add_argument("csv_path", type=Path)
    p_val.add_argument("contract_path", type=Path)

    p_drift = sub.add_parser("drift", help="Compute PSI drift between baseline and current CSV")
    p_drift.add_argument("baseline_csv", type=Path)
    p_drift.add_argument("current_csv", type=Path)
    p_drift.add_argument("--cols", required=True, help="Comma-separated numeric column names")

    args = parser.parse_args(argv)
    if args.cmd == "profile":
        prof = profile_csv(args.csv_path)
        print(json.dumps(prof, indent=2) if args.format == "json" else render_markdown_report(prof))
        return 0

    if args.cmd == "validate":
        with args.csv_path.open("r", encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
        prof = profile_csv(args.csv_path)
        contract = json.loads(args.contract_path.read_text(encoding="utf-8"))
        violations = validate_contract(prof, rows, contract)
        print(json.dumps({"violations": violations}, indent=2))
        return 1 if violations else 0

    if args.cmd == "drift":
        with args.baseline_csv.open("r", encoding="utf-8", newline="") as f1, args.current_csv.open("r", encoding="utf-8", newline="") as f2:
            b_rows = list(csv.DictReader(f1))
            c_rows = list(csv.DictReader(f2))
        cols = [c.strip() for c in args.cols.split(",") if c.strip()]
        res = detect_drift(b_rows, c_rows, cols)
        print(json.dumps(res, indent=2))
        return 1 if any(v["status"] == "severe" for v in res.values()) else 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
