# Quantum Cricket Live Center

One-screen dashboard for all 1-over, 5-over and 20-over matches. FastAPI
serves the UI and browser WebSocket; each match card updates as a provider event
arrives. Filters only change the view; all fixture cards stay on the feed.

## Run in PyCharm (Windows)

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python run.py
```

Open http://127.0.0.1:8765. Default mode is **PREVIEW / NOT LIVE** and uses
synthetic sample cards.

## Connect local trained AI models

The model loader expects `models/multiformat_models.joblib` (or `MODEL_PATH`
in `.env`). The private artifact contains 1/5/20-over models for innings 1
and 2. When loaded, a new match state triggers a new winner estimate. Missing
weights show **MODEL NOT LOADED**; the app never fabricates a win percentage.

The model artifact is deliberately excluded from public Git. Use a private
local copy and do not commit the `.joblib` file.

## Authorized provider feed

The connector is disabled by default. Obtain written provider authorization
and the official production API/WebSocket contract before enabling automated
monitoring. A demo login or a diagnostic endpoint responding is not permission.

After approval, set these local `.env` values:
- `DEMO_MODE=0`
- `PROVIDER_WRITTEN_PERMISSION=YES`
- `PROVIDER_PERMISSION_REFERENCE=<private approval reference>`
- `PROVIDER_FIXTURE_LIST_URL=https://...`
- `PROVIDER_WS_URL_TEMPLATE=wss://.../{match_id}`
- `PROVIDER_ORIGIN=https://approved-origin.example`

Do not commit `.env`, credentials, provider responses, raw data or model
weights. The generic adapter may need field mapping from the approved production
schema. All discovered fixtures are shown; concurrent sockets are bounded by
`MAX_MATCH_STREAMS` (default 20).

## Checks

```bash
python -m unittest discover -s tests -v
python -m compileall -q .
node --check web/app.js
```
