# Quantum Cricket Live Center

This branch contains a PyCharm-ready, single-screen dashboard for multi-format
cricket matches. It has animated cards, ALL / 1-over / 5-over / 20-over filters,
search, one browser WebSocket stream for all cards, and a FastAPI backend.

## Pull in PyCharm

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

Open http://127.0.0.1:8765. Default mode is **PREVIEW / NOT LIVE** and displays
synthetic sample cards. It is not connected to the provider.

## Provider integration gate

The website's published terms require written authorization for automated
monitoring/extraction. Having a demo login or observing a diagnostic endpoint
respond does not authorize a production feed. Obtain written permission and the
official production API/WebSocket contract first.

After approval, set the environment values in your local `.env`:
- `DEMO_MODE=0`
- `PROVIDER_WRITTEN_PERMISSION=YES`
- `PROVIDER_PERMISSION_REFERENCE=<private approval reference>`
- `PROVIDER_FIXTURE_LIST_URL=https://...`
- `PROVIDER_WS_URL_TEMPLATE=wss://.../{match_id}`
- `PROVIDER_ORIGIN=https://approved-origin.example`

No secrets, provider responses, raw match data or model weights belong in this
public repository. The generic adapter accepts a fixture list (or
`matches`/`fixtures` object) and per-match JSON WebSocket messages; update
`app.py` mapping only from the exact provider-approved schema. The dashboard
keeps all fixtures visible; `MAX_MATCH_STREAMS` bounds simultaneous sockets.

## Win probability

This public source does not include model weights. The UI only renders win
probability fields when supplied by an attached predictor/feed. It deliberately
does not invent an AI percentage. Local trained model artifacts should remain
on your machine and outside Git.
