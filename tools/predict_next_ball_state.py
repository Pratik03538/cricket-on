#!/usr/bin/env python3
"""Experimental next-scoregrid-slot probability estimates for a live T20 chase.

Only 307 virtual matches back this model; this is for research/UI experimentation,
not betting advice. Source scoregrid slots are not guaranteed legal-ball events.
"""
from __future__ import annotations
import argparse, json, re
from pathlib import Path
import joblib
import pandas as pd

WICKET_CODES = {"Ct", "Bld", "RO", "RO1", "Lbw", "Stm", "Hit Wkt"}

def runs(code: str) -> int:
    if code == "RO1":
        return 1
    match = re.match(r"^(\d+)", code or "")
    value = int(match.group(1)) if match else 0
    if (code or "").endswith(("w", "n")):
        value += 1
    return value

def is_wicket(code: str) -> int:
    return int(code in WICKET_CODES)

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, default=Path(__file__).with_name("next_ball_binary_models.joblib"))
    parser.add_argument("--target", type=int, required=True)
    parser.add_argument("--score", type=int, required=True)
    parser.add_argument("--wickets-lost", type=int, required=True)
    parser.add_argument("--legal-balls-used", type=int, required=True,
                        help="Legal balls completed (wide/no-ball do not count), 0..120.")
    parser.add_argument("--recent-outcomes", default="",
                        help="Last scoregrid outcomes in chronological order, comma-separated.")
    parser.add_argument("--last-over-runs", type=int, default=0)
    parser.add_argument("--last-over-wickets", type=int, default=0)
    args = parser.parse_args()
    if not args.model.exists():
        parser.error(f"Model not found: {args.model}")
    if args.target < 1 or args.score < 0 or not 0 <= args.wickets_lost <= 10 or not 0 <= args.legal_balls_used <= 120:
        parser.error("Invalid chase state values.")
    if args.score >= args.target:
        print(json.dumps({"status": "TARGET_ALREADY_REACHED",
                          "note": "No next chase outcome should be predicted."}, indent=2))
        return

    model = joblib.load(args.model)
    recent = [item.strip() for item in args.recent_outcomes.split(",") if item.strip()][-6:]
    unknown = [item for item in recent
               if item not in WICKET_CODES and not re.match(r"^\d+[wlnb]?$", item)]
    if unknown:
        parser.error(f"Unknown source outcome codes: {unknown}")
    values = [runs(item) for item in recent]
    wickets = [is_wicket(item) for item in recent]
    dots = [int(run == 0 and wicket == 0) for run, wicket in zip(values, wickets)]
    boundaries = [int(run >= 4 and wicket == 0) for run, wicket in zip(values, wickets)]
    balls_left = max(0, 120 - args.legal_balls_used)
    needed = args.target - args.score
    features = {
        "target": args.target,
        "first_innings_score": args.target - 1,
        "score_before": args.score,
        "wickets_lost_before": args.wickets_lost,
        "wickets_in_hand_before": 10 - args.wickets_lost,
        "over_sequence_index": min(20, args.legal_balls_used // 6 + 1),
        "legal_balls_used_before": args.legal_balls_used,
        "legal_balls_remaining_before": balls_left,
        "runs_needed_before": needed,
        "required_run_rate_before": needed * 6 / balls_left if balls_left else 99.0,
        "current_run_rate_before": args.score * 6 / args.legal_balls_used if args.legal_balls_used else 0.0,
        "last3_runs": sum(values[-3:]),
        "last6_runs": sum(values),
        "last3_wickets": sum(wickets[-3:]),
        "last6_wickets": sum(wickets),
        "last3_dots": sum(dots[-3:]),
        "last6_dots": sum(dots),
        "last6_boundaries": sum(boundaries),
        "consecutive_dots": 0,
        "last_over_runs": args.last_over_runs,
        "last_over_wickets": args.last_over_wickets,
    }
    for run, wicket in zip(reversed(values), reversed(wickets)):
        if run == 0 and wicket == 0:
            features["consecutive_dots"] += 1
        else:
            break

    row = pd.DataFrame([[features[name] for name in model["features"]]],
                       columns=model["features"])
    output = {
        "status": "EXPERIMENTAL_ESTIMATE",
        "current_state": {
            "target": args.target, "score": args.score,
            "wickets_lost": args.wickets_lost,
            "legal_balls_used": args.legal_balls_used,
            "balls_remaining": balls_left, "runs_needed": needed,
            "required_run_rate": round(features["required_run_rate_before"], 2),
            "recent_outcomes": recent,
        },
        "next_scoregrid_slot_probabilities_pct": {},
        "note": (
            "Experimental estimates trained on only 307 virtual Quantum matches. "
            "Not a betting recommendation. Scoregrid slots are not guaranteed full legal-ball events."
        ),
    }
    for label, classifier in model["models"].items():
        classes = list(classifier.classes_)
        output["next_scoregrid_slot_probabilities_pct"][label] = round(
            float(classifier.predict_proba(row)[0, classes.index(1)]) * 100, 2
        )
    print(json.dumps(output, indent=2))

if __name__ == "__main__":
    main()
