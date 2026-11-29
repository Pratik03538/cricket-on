# cricket-on — match data research

This repository is currently a clean starting point for the Intelligent Cricket / Decimal Cricket match-data investigation.

## Current evidence (2026-11-29)

- Public listing page: https://intelligentcricket.com/games
- Public match pages render a Next.js shell; the eCricket scoreboard page embeds a widget at `https://widget.decimalcricket.net/?id=<MATCH_ID>`.
- The eCricket page sample inspected was `88012ECRIC2026` (eIPL, dated 28/11/2026 10:59). Its widget showed **“Please select a game”** during remote inspection.
- The widget host's root/robots/manifest and likely public documentation paths did not reveal a usable API endpoint.
- **No public match-data API has been confirmed. No 1,000-match dataset has been downloaded.**
- Quantum Cricket completed listings showed short formats (Turbo 1-over and Fast 5 5-over examples). The eCricket first 20 cards showed `0/0 ovs.`; that is not evidence of a standard T20 match.

See [research status](docs/research-status.md).

## Capture the public browser network

Use this from Kali/Linux or another authorized local machine with Chromium support:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m playwright install chromium

python tools/inspect_widget_network.py \
  --match-url 'https://intelligentcricket.com/games/completed-game?id=306635QUANTUM2026&page=1' \
  --out captures
```

The tool visits a public completed match, records request/response metadata and public JSON responses initiated by the page and its iframes, and writes a frame/script/resource inventory. Sensitive query parameter values and common secret fields are redacted. It does not sign in, bypass controls, or submit forms.

To inspect the eCricket widget too:

```bash
python tools/inspect_widget_network.py \
  --match-url 'https://intelligentcricket.com/games/scoreboard-demo?id=88012ECRIC2026' \
  --out captures-ecric
```

## Next step before bulk collection

Run the network capture on a machine where the widget's JavaScript is enabled. Inspect the captured JSON/XHR responses and identify:
1. the public match-list endpoint and pagination parameters;
2. the public match-detail endpoint;
3. the schema for innings, batting, bowling, extras and delivery events;
4. any rate limits or access restrictions.

Only after these are confirmed should a bulk collector request the first 1,000 completed matches. Keep concurrency low (default 2–3), add retries/backoff, preserve raw responses, and validate innings totals against deliveries. Do not commit cookies, bearer tokens, session values, or other credentials.

## Data layout target

The eventual normalized dataset should keep separate entities for matches, teams, players, innings, batting, bowling, extras, wickets, partnerships and deliveries. Missing source fields remain null; raw source payloads should be retained separately for traceability.
