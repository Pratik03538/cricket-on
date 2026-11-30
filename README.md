# cricket-on — match data research

This repository is a research workspace for Intelligent Cricket / Decimal Cricket match data.

## Current verified position

- Intelligent Cricket's public Games page exposes Quantum Cricket, eCricket, Hit or Miss, Big Hitters and Quantum Kabaddi.
- Quantum Cricket completed examples inspected so far include 1-over Turbo and 5-over Fast 5 formats. This is virtual/Quantum cricket; do not equate it with real-world IPL match history merely because a tournament label contains "IPL".
- The supplied QUANTUM fixture endpoint is independently verified: `match_in_progress="true"` returned 10 live fixtures from 128 total, while `"false"` returned 10/10 completed fixtures on page 1 and reported 219,607 total matching fixtures in the 2026-11-30 snapshot.
- The supplied WebSocket route connected for completed match `306749QUANTUM2026` and returned winner, innings totals, a 46-entry scoreboard array and 4 ball events. It did **not** include the full batting/bowling cards or the complete ball-by-ball sequence.
- The fixture response sample is metadata-only: it provides match IDs, names, status and timestamps, but the sampled completed records do not contain usable final scorecards or ball-by-ball history.
- Exact run output: [GitHub Actions probe #1](https://github.com/Pratik03538/cricket-on/actions/runs/46367326995); [download its JSON artifact](https://github.com/Pratik03538/cricket-on/actions/runs/46367326995/artifacts/15353006627). Detailed findings: [historical data endpoint research](docs/historical-data-endpoint-research.md).
- **A completed-match WebSocket summary is confirmed, but a full scorecard/detail or complete ball-by-ball history endpoint is not. No 100-match detailed dataset has been collected.**
- Decimal Data advertises a scoped historical cricket export with timestamped ball-by-ball data and IPL coverage: https://www.decimaldatagroup.com/historical-cricket-data-and-odds. The page does not publish a self-service historical API specification.
- Published Decimal Data website terms prohibit automated scraping, extraction and bulk downloads without prior written consent. See [API access and permission requirements](docs/API_ACCESS.md).

## Repository tools

- `tools/probe_quantum_api.py`: Python-only, low-volume probe of the supplied fixture endpoint. Tests `match_in_progress=true/false` at 10 records per page; optional `--websocket` reads at most one message from the first live match.
- `tools/probe_completed_match_feed.py`: one-match WebSocket diagnostic for a completed match; reads at most three messages and records the complete observed scoreboard array.
- `tools/inspect_widget_network.py`: diagnostic browser capture utility. Use it only within provider-approved test/demo scope and applicable written permission.
- `tools/collect_authorized_api.py`: generic collector for an officially documented, contract-authorized API. It has no vendor endpoint guesses and caps each run at 1,000 matches.
- `schemas/match-record.schema.json`: normalized target schema.
- `samples/quantum-match-306635.json`: one exploratory sample with reconciliation warnings.
- `tools/validate_sample.py`: sample integrity report.

## Setup on Kali/Linux

```bash
git clone https://github.com/Pratik03538/cricket-on.git
cd cricket-on
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m playwright install chromium
```

### Run the low-volume Python API probe

```bash
python tools/probe_quantum_api.py
```

To additionally open the supplied live WebSocket for one match ID returned by the live fixture response and read at most its first message:

```bash
python tools/probe_quantum_api.py --websocket
```

The script checks only page 1 with 10 fixtures for each `match_in_progress` value. Its timestamped JSON report is written to `captures/` (git-ignored).

For an explicitly authorized historical API integration, obtain the provider's production guide and written permission first. Copy `api_config.example.json` to local `api_config.json`, fill it only from the official guide, and export the credential as an environment variable. Never commit API credentials or the local config.

```bash
export DECIMAL_API_TOKEN='your-production-api-token'
python tools/collect_authorized_api.py \
  --config api_config.json \
  --limit 1000 \
  --concurrency 2 \
  --authorized
```

The collector writes timestamped raw response folders under `data/authorized-api/`. That output is git-ignored by default; check the provider's storage and redistribution terms before sharing it.

## Tests

```bash
python -m compileall -q tools
python -m unittest discover -s tests -v
python -m json.tool schemas/match-record.schema.json >/dev/null
python tools/validate_sample.py
```

## Live multi-format dashboard

See [LIVE_DASHBOARD.md](LIVE_DASHBOARD.md) for the PyCharm-ready one-screen
live match center (1-over, 5-over and 20-over), preview setup, model training
and the provider authorization gate. Source bundle: `live_dashboard/`.
