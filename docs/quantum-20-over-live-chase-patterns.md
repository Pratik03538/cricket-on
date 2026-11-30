# Quantum 20-over live chase and next-scoregrid-slot research

## Scope and dataset

This is a research analysis of 307 completed Quantum virtual matches: 225 IPL/Legends and 82 WPL. There are 35,161 ordered second-innings scoregrid slots after removing three trailing placeholders that appeared after the target had already been reached.

It is **not a reliable betting model**. The source is a scoregrid, not a complete legal-ball feed; it lacks per-slot batter/non-striker identifiers and event timestamps.

## Useful chase-state findings

The strongest match-state separator in this sample was required run rate combined with wickets and innings stage—not wicket count or score alone.

Among unique matches that entered a state during overs 8–15:

| Chase state | Matches | Chase wins | Win rate |
|---|---:|---:|---:|
| 3–4 wickets down, score below 100 | 189 | 80 | 42.3% |
| 3–4 down, required rate <= 8 | 105 | 85 | 81.0% |
| 3–4 down, required rate 8–10 | 99 | 42 | 42.4% |
| 3–4 down, required rate > 10 | 109 | 20 | 18.3% |
| 3–4 down, score < 100, required rate <= 8 | 76 | 57 | 75.0% |
| 3–4 down, score < 100, required rate > 10 | 89 | 14 | 15.7% |

At exactly four wickets down, score <100 and required rate <=8, 26 of 36 unique matches (72.2%) were eventually chased successfully. This is a historical analogue rate, not a live probability for any new match.

A low score with four wickets down can still be recoverable when enough balls remain. Conversely, a team can look on track and collapse: four unique matches in this snapshot had <=4 wickets down and required rate <=8, then lost at least three wickets over the next three overs and ultimately lost.

## Recent wicket clusters

For 3–4 wickets already lost, the next scoregrid-slot wicket frequency was 5.17%. When at least two wickets had fallen in the previous six scoregrid slots, the next-slot wicket rate was 4.74%, while dot outcomes rose to 35.7% and boundary outcomes fell to 12.8%.

This does **not** support the assumption that another wicket is especially likely immediately after a wicket cluster.

## Next-slot outcome base rates

Across 35,161 second-innings scoregrid slots:

| Next outcome | Count | Share |
|---|---:|---:|
| Single | 13,936 | 39.63% |
| Dot | 11,127 | 31.65% |
| Four | 4,593 | 13.06% |
| 2–3 runs | 2,239 | 6.37% |
| Wicket | 1,687 | 4.80% |
| Six or more | 1,499 | 4.26% |
| Five | 80 | 0.23% |

Next-slot wicket frequency rose from 3.55% in overs 1–6 to 4.96% in overs 7–15 and 6.46% in overs 16–20. These remain historical frequencies, not a prediction guarantee.

## Model evaluation

The chronological holdout used the first 245 matches for training and the latest 62 matches for testing. A seven-class classifier achieved 41.2% accuracy versus a 39.4% prior-only baseline, but it predicted only singles and dots on the holdout and failed to identify any wicket, four, six or multi-run class.

Separate binary models were only weakly better than historical rates:

| Event | Holdout prevalence | ROC-AUC | Average precision |
|---|---:|---:|---:|
| Wicket | 4.62% | 0.569 | 0.058 |
| Boundary (4+) | 17.79% | 0.579 | 0.223 |
| Dot | 31.98% | 0.596 | 0.408 |

For wicket prediction, Brier score was 0.04397 versus 0.04405 for a prior-only probability. This is a very small improvement. At a 50% threshold the model predicted zero wickets and zero boundaries. Overall accuracy is misleading because these events are rare.

## Running the experimental state estimator

Install the tested inference dependencies from requirements-live-predictor.txt. Keep the model file next_ball_binary_models.joblib beside the script; the trained model is distributed only inside the local research archive, not in this public repository.

Example:

    python tools/predict_next_ball_state.py --target 169 --score 81 --wickets-lost 4 --legal-balls-used 53 --recent-outcomes '1,0,Ct,1,4,0' --last-over-runs 9 --last-over-wickets 1

The output contains independent experimental estimates for wicket, boundary and dot on the next scoregrid slot. They do not sum to 100% because other outcomes exist.

## Data-quality limitations

- Only 307 virtual matches, with just 62 matches in the chronological holdout.
- 118 of 5,786 second-innings over rows disagree with code-derived run totals; wicket deltas reconciled in all rows.
- The scoregrid does not supply per-delivery batter/non-striker identity or timestamps.
- The source includes virtual IPL/Legends and WPL competitions; this does not establish transferability to real-world cricket.
- The estimates are for research/dashboard experimentation only, not reliable betting decisions or stake sizing.

## Related files

- tools/predict_next_ball_state.py — CLI estimator.
- requirements-live-predictor.txt — tested inference dependencies.
- data/quantum-10000-cleaned/live_chase_summary.json — aggregate metrics only.

Raw match-level event data, case examples and trained model weights are not committed to this public repository pending written provider permission for bulk redistribution.
