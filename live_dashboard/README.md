# Quantum Cricket Live Center

A PyCharm-ready one-screen dashboard for Intelligent Cricket / QUANTUM matches. It brings 1-over, 5-over and 20-over fixtures onto one board, with filters/search, live score/overs, target/RRR, recent-ball chips and local XGBoost winner probabilities when matching model weights are available.

## Understand the two connections

The dashboard has two different connections:

- **Dashboard channel:** browser to this FastAPI app. It can be online even when no cricket provider is connected.
- **Provider feed:** this app to the approved fixture API and the per-match WebSocket. Only provider events can populate real match scores.

The header now reports dashboard-channel health separately from provider status. The provider status panel shows the server's current provider note. A successful fixture-list request is not treated as proof that a score WebSocket is streaming; live-feed wording is shown only after a match event reaches the app.

## Intelligent Cricket owner-mode live feed

This deployment is intended to display the owner's own Intelligent Cricket
QUANTUM matches inside Cricket One. It uses the fixture-list connector
(`POST /api/db/getFixtureList`, `match_in_progress=true`) and one score
WebSocket per selected live match. The integration normalizes Turbo Classic
(1 over), Fast 5 (5 overs), and IPL/WPL-style Quantum fixtures (20 overs).

The live page has two layers:

- The dashboard summary card receives fixture metadata and score events through
  the app's FastAPI/WebSocket channel.
- Expanding **FULL LIVE SCORECARD** loads the same Decimal Cricket widget iframe
  used by the Intelligent Cricket match page, so the detailed scorecard remains
  the source of truth for batter rows and ball-by-ball display.

Set `IC_OWNER_MODE=YES` for this owner-operated deployment. Owner mode bypasses
the third-party written-permission reference gate; it does not bypass URL
validation, and the connector still requires HTTPS/WSS endpoints. The defaults
are the previously tested Intelligent Cricket fixture and score-feed URL
shapes. If your production URLs differ, override them in the local `.env`.

For a deployment that is not operated by the Intelligent Cricket site owner,
set `IC_OWNER_MODE=NO`; then `IC_WRITTEN_PERMISSION=YES` and a non-empty
`IC_PERMISSION_REFERENCE` are required. Do not commit credentials or private
configuration.

The dashboard deliberately distinguishes `FIXTURES_OK`, `STREAM_CONNECTED`
and `STREAMING`: a fixture list or WebSocket handshake is not presented as a
live score event until an actual event arrives. The connector polls fixture
metadata at `IC_FIXTURE_POLL_SECONDS` and caps concurrent match streams with
`IC_MAX_WEBSOCKET_CONNECTIONS`.
## PyCharm / Windows

~~~powershell
git fetch origin
git checkout feature/live-multiformat-dashboard
git pull --ff-only
cd live_dashboard

py -3.12 -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
~~~

Open live_dashboard as the PyCharm project and select .venv\\Scripts\\python.exe as its interpreter.

Run:

~~~powershell
python run.py
~~~

Open http://127.0.0.1:8765. The default configuration is DEMO_MODE=0, DATA_PROVIDER=intelligentcricket and IC_OWNER_MODE=YES, so the owner-mode Quantum connector starts automatically. Set DEMO_MODE=1 only to inspect synthetic preview cards; they are not real matches.

## Local multi-format winner models

The local model bundle contains six independently selected tree-based estimators: 1/5/20 overs × first innings/chase. Each slot selects XGBoost or ExtraTrees using match-weighted chronological holdout Brier score. Public Git does not contain the model weights or historical match databases.

Install the companion model ZIP so this file exists:

live_dashboard/models/multiformat_models.joblib

The v2 training report is in [docs/model-training-v2-report.md](../docs/model-training-v2-report.md). It records the 6,879-match source dataset, 6,861 retained matches, validation methodology and per-format results. First-innings estimates are materially weaker than chase estimates; 20-over holdout size is small. Results are retrospective experiments on virtual QUANTUM matches, not prospective validation for real IPL/WPL cricket.

Every new provider event updates the match state and selects the matching format/innings model. The model estimates winner probability, not the next ball. Unknown format, missing first-batting-team mapping or absent model weights results in no prediction rather than a made-up percentage.

## Alternative: ordinary real-world cricket through CricAPI

Set `DATA_PROVIDER=cricapi` and `CRICAPI_API_KEY` in the local `.env`. CricketData documents a registered lifetime-free API key with a 100-hit/day test allowance. Current-match responses provide match names, match type, status and score summaries; this is not a per-ball QUANTUM feed. The app refuses to start this provider without the key. See https://cricketdata.org/how-to-get-started-with-cricket-data/ and https://cricketdata.org/live-cricket-score-api/.

## Enable the real Intelligent Cricket provider only after written approval

After written approval and the official production integration guide are received, update the local .env:

- DEMO_MODE=0
- IC_WRITTEN_PERMISSION=YES
- IC_PERMISSION_REFERENCE=<private local approval reference>
- IC_FIXTURE_LIST_URL=<provider-approved fixture-list URL>
- IC_WS_URL_TEMPLATE=<provider-approved WSS URL containing {match_id}>
- IC_ORIGIN=<provider-approved origin>

.env.example pre-fills the previously observed diagnostic URL shapes, but these are not documented production endpoints. Keep IC_WRITTEN_PERMISSION=NO until the provider explicitly confirms their use. Never commit credentials, .env, raw provider payloads, match/player datasets or model weights.

IC_MATCH_TYPES defaults to QUANTUM. The adapter sends match_in_progress=true, follows the fixture page count up to IC_MAX_PAGES and filters out old fixtures that the sampled response still labelled as in progress. IC_MAX_FIXTURE_AGE_HOURS defaults to 4. All accepted fixture cards are visible; IC_MAX_WEBSOCKET_CONNECTIONS (default 20) bounds concurrent per-match streams. The dashboard reports active and waiting streams. Increase concurrency only to the limit the provider authorizes.

## Checks

~~~powershell
python -m unittest discover -s tests -v
python -m compileall -q app.py predictor.py run.py tests
node --check web/app.js
~~~
