# Quantum Cricket Live Center

PyCharm-ready animated multi-format match dashboard. It shows all configured
1-over, 5-over and 20-over match cards on one screen, with filters, search and
browser WebSocket updates.

## Pull and run

```powershell
git fetch origin
git checkout feature/live-multiformat-dashboard
git pull
cd live_dashboard
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python run.py
```

Open http://127.0.0.1:8765. Default mode says PREVIEW / NOT LIVE and displays
synthetic sample cards.

## Local multi-format AI

The backend supports local models for 1/5/20 overs × innings 1/2. Public Git
excludes private `.joblib` weights. Put the model file at
`live_dashboard/models/multiformat_models.joblib`, or set `MODEL_PATH`.
Missing or unreadable weights display MODEL NOT LOADED; no probabilities are
invented.

## Actual provider feed

The provider connector stays disabled until written permission and the official
production API/WebSocket contract exist. A demo account or diagnostic endpoint
does not grant automated monitoring rights. See `live_dashboard/README.md`
for the gated local configuration. Do not commit credentials, raw feed data or
model weights.
