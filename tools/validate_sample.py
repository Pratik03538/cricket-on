#!/usr/bin/env python3
"""Validate the exploratory sample's shape and report arithmetic differences."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "samples" / "quantum-match-306635.json"
SCHEMA = ROOT / "schemas" / "match-record.schema.json"


def main() -> int:
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    sample = json.loads(SAMPLE.read_text(encoding="utf-8"))

    required = schema["required"]
    missing = [key for key in required if key not in sample]
    if missing:
        raise SystemExit(f"Missing required top-level keys: {missing}")

    print(f"Sample: {sample['source_match_id']}")
    print(f"Innings: {len(sample.get('innings', []))}")
    warnings = []

    for innings in sample.get("innings", []):
        batting_total = sum(row.get("runs", 0) for row in innings.get("batting", []))
        delivery_total = sum(
            row.get("total_runs") or 0 for row in innings.get("deliveries", [])
        )
        score_total = innings.get("runs")

        if batting_total != score_total:
            warnings.append(
                f"Innings {innings['innings_number']}: batting rows sum to "
                f"{batting_total}, scorecard shows {score_total}"
            )
        if delivery_total != score_total:
            warnings.append(
                f"Innings {innings['innings_number']}: delivery runs sum to "
                f"{delivery_total}, scorecard shows {score_total}"
            )

    if warnings:
        print("DATA QUALITY WARNINGS (expected for this exploratory sample):")
        for warning in warnings:
            print(f"- {warning}")
    else:
        print("No arithmetic warnings.")
    print("JSON structure check passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
