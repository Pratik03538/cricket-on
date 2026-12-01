# Cricket One — multi-format winner model v2

## Dataset used

Training used the three locally held, format-separated clean QUANTUM SQLite datasets. The package contains 6,879 completed matches in total. The training reconstruction retained **6,861 matches** after validation:

| Format | Source matches | Retained | Excluded |
|---|---:|---:|---:|
| 1 over | 5,354 | 5,354 | 0 |
| 5 overs | 1,218 | 1,204 | 14 |
| 20 overs | 307 | 303 | 4 |
| **Total** | **6,879** | **6,861** | **18** |

The 18 exclusions had scoregrid cumulative totals that did not reconcile with the innings scorecard. No synthetic labels were created. The target is whether the toss-derived first-batting team won, calculated from the final innings totals; tied scores were excluded.

The scoregrid repeats cumulative over totals across delivery slots. The trainer reconstructs delivery-state features from outcome codes, reconciles small run-code discrepancies to the authoritative over total, and checks final innings runs/wickets against the scorecard. The provider's cumulative wickets are used as the authoritative wicket count. The source does not guarantee a fully detailed legal-ball feed or batter/non-striker identity.

## Validation design

- Separate model for each format × innings (six slots).
- Last 20% of matches by start time held out chronologically.
- Training matches must have ended strictly before the first validation match began; overlapping fixtures are embargoed.
- Validation scoring weights each match equally so matches with more populated delivery slots do not dominate.
- Candidate selection compares XGBoost and ExtraTrees by lower match-weighted Brier score, with AUC as tie-breaker.
- After holdout evaluation, the selected estimator is refit on all eligible historical matches for the deployable bundle.

## Holdout results

| Format | Innings | Selected estimator | Match-weighted balanced accuracy | Match-weighted AUC | Match-weighted Brier | Validation matches | Validation states |
|---|---:|---|---:|---:|---:|---:|---:|
| 1 over | 1 | XGBoost | 67.963% | 0.75148 | 0.20345 | 1,071 | 6,426 |
| 1 over | 2 | XGBoost | 86.583% | 0.95014 | 0.09150 | 1,071 | 5,541 |
| 5 overs | 1 | XGBoost | 63.551% | 0.69283 | 0.22029 | 241 | 7,433 |
| 5 overs | 2 | ExtraTrees | 79.493% | 0.89271 | 0.13310 | 241 | 6,968 |
| 20 overs | 1 | XGBoost | 61.987% | 0.68696 | 0.22001 | 61 | 7,489 |
| 20 overs | 2 | ExtraTrees | 77.844% | 0.87132 | 0.14646 | 61 | 7,134 |

The first-innings models are materially weaker than the chase models; their probabilities should be treated as low-confidence context, not a reliable winner call. The 20-over validation contains only 61 held-out matches, so its metrics have substantial uncertainty. These are retrospective results on virtual QUANTUM matches, not prospective results for real IPL/WPL cricket or a guarantee of live accuracy.

## Runtime compatibility

The bundle keeps the existing `features` and `formats[format][innings]` structure expected by `live_dashboard/predictor.py`. It contains six estimators with `predict_proba`; model weights are intentionally not committed to this public repository. Install the companion `multiformat_models.joblib` into `live_dashboard/models/` locally. Keep `.env`, historical databases, raw provider payloads and credentials out of Git.