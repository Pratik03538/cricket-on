# Quantum Cricket Live Center

One animated screen for all 1-over, 5-over and 20-over match cards. Built for local PyCharm use with FastAPI and browser WebSocket updates.

## Run in PyCharm (Windows)

\`\`\`powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python run.py
\`\`\`

Open http://127.0.0.1:8765. Default mode is clearly labelled **PREVIEW / NOT LIVE** and uses synthetic sample cards.

## Authorized provider connection

The connector is disabled by default. Published provider terms require written authorization before automated monitoring/extraction. A demo login or a diagnostic endpoint that responds is not production-feed permission.

After obtaining written authorization and production feed documentation, configure the approved fixture list and per-match WSS template in \`.env\`:

- \`DEMO_MODE=0\`
- \`PROVIDER_WRITTEN_PERMISSION=YES\`
- \`PROVIDER_PERMISSION_REFERENCE=<private approval reference>\`
- \`PROVIDER_FIXTURE_LIST_URL=https://...\`
- \`PROVIDER_WS_URL_TEMPLATE=wss://.../{match_id}\`
- \`PROVIDER_ORIGIN=https://approved-origin.example\`

Never commit \`.env\`, tokens, credentials, raw provider responses or private datasets. Fixture response may be a list or contain \`matches\`/\`fixtures\`; websocket messages are JSON. Map the provider's exact production field names in \`app.py\` if the approved schema differs. All fixture cards stay visible; \`MAX_MATCH_STREAMS\` limits concurrent sockets.

## Prediction display

This public source package contains no model weights or provider datasets. It displays win probabilities only when a connected live feed provides explicit \`win_a\`/\`win_b\` fields. Preview percentages are synthetic and not predictions. Add locally trained models only on your own machine; do not commit weights.

## Checks

\`\`\`bash
python -m unittest discover -s tests -v
python -m compileall -q .
node --check web/app.js
\`\`\`
