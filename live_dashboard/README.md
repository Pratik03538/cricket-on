# Quantum Cricket Live Center

A PyCharm-ready one-screen dashboard for Intelligent Cricket / QUANTUM matches. It brings 1-over, 5-over and 20-over fixtures onto one board, with filters/search, live score/overs, target/RRR, recent-ball chips and local XGBoost winner probabilities when matching model weights are available.

## Understand the two connections

The dashboard has two different connections:

- **Dashboard channel:** browser to this FastAPI app. It can be online even when no cricket provider is connected.
- **Provider feed:** this app to the approved fixture API and the per-match WebSocket. Only provider events can populate real match scores.

The header now reports dashboard-channel health separately from provider status. The provider status panel shows the server's current provider note. A successful fixture-list request is not treated as proof that a score WebSocket is streaming; live-feed wording is shown only after a match event reaches the app.

## Provider access: read before enabling

An optional CricAPI adapter is available for ordinary real-world cricket. It requires a registered CricketData API key; see https://cricketdata.org/how-to-get-started-with-cricket-data/. It does not provide the Intelligent Cricket QUANTUM virtual fixtures. The repository also contains a narrowly scoped Intelligent Cricket integration based on the endpoints previously supplied and tested in this project: POST /api/db/getFixtureList with match_in_progress=true returns current fixture metadata, and the associated per-match WebSocket route has returned event.scoreboard, event.scoreline and event.score for a tested live match. The WebSocket probe was limited to a small number of messages and does not prove full scorecard or complete historical ball-by-ball coverage. Fixture discovery success is shown as FIXTURES_OK; the dashboard only reports STREAMING after an actual score event arrives.

Decimal's official Scoring Data product page describes scoring data delivered by API and embeddable widgets, and directs prospective customers to request a demo or speak to a specialist: https://www.decimaldatagroup.com/scoring-data

This repository's API access note records that prior written permission and a production agreement are required before automated polling/extraction. A demo login or a reachable diagnostic URL is not production access. The website terms prohibit automated access/extraction without prior written consent: https://www.decimaldatagroup.com/terms-of-use. Do not use Selenium/Playwright to scrape the site's rendered DOM as a workaround. Do not enable the Intelligent Cricket connector until the provider confirms the production endpoints, authentication, polling interval, pagination and WebSocket connection limit in writing. The default DATA_PROVIDER is intelligentcricket and the authorization gate remains enabled.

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
Copy-Item .env.example .env
~~~

Open live_dashboard as the PyCharm project and select .venv\\Scripts\\python.exe as its interpreter.

Run:

~~~powershell
python run.py
~~~

Open http://127.0.0.1:8765. The default configuration is DEMO_MODE=0 and DATA_PROVIDER=intelligentcricket. Without the written-approval settings, it stays DISCONNECTED and makes no provider requests. Set DEMO_MODE=1 only to inspect synthetic preview cards; they are not real matches.

## Local XGBoost models

The model bundle contains 6 XGBoost estimators: 1/5/20 overs × first innings/chase. Public Git does not contain the weights. Download the companion model ZIP from this conversation and extract it inside live_dashboard so this file exists:

live_dashboard/models/multiformat_models.joblib

Every new provider event updates the match state and selects the matching format/innings model. The model estimates the winner probability, not the next ball. Unknown format, missing first-batting-team mapping or absent model weights results in no prediction rather than a made-up percentage.

The model was trained on derived virtual QUANTUM matches. Its chronological holdout metrics are retrospective experiments, not a prospective validation of future live fixtures or real IPL/WPL results.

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
