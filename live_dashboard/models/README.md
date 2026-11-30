# Local model weights (not committed)

Place the private artifact at `live_dashboard/models/multiformat_models.joblib`,
or set `MODEL_PATH` in your local `.env`. It should contain model entries for
formats `1`, `5`, `20`, each with innings `1` and `2`, a classifier with
`predict_proba`, and the exact ordered feature list.

The app reports MODEL NOT LOADED if the artifact is absent/unreadable. Never
commit `.joblib` weights or private training data to this public repo.
