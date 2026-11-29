# cricket-on — match data research

This repository is a research workspace for Intelligent Cricket / Decimal Cricket match data.

## Current verified position

- Intelligent Cricket's public Games page exposes Quantum Cricket, eCricket, Hit or Miss, Big Hitters and Quantum Kabaddi.
- Quantum Cricket completed examples inspected so far were 1-over Turbo and 5-over Fast 5 formats. The eCricket listing's `0/0 ovs.` notation did not prove a 20-over format.
- eCricket match `88012ECRIC2026` rendered a match header but its embedded Decimal widget stayed at “Please select a game”; no usable public JSON endpoint was observed.
- Decimal Data officially advertises scoring APIs/widgets for scorecards, scoregrids, live stats, commentary and player/team/venue stats. Its integration guide and coverage details are supplied by enquiry: https://www.decimaldatagroup.com/scoring-data
- Decimal Data also advertises a scoped historical cricket data export with timestamped ball-by-ball data, explicitly including IPL coverage: https://www.decimaldatagroup.com/historical-cricket-data-and-odds
- **No public production historical endpoint has been confirmed and zero of the requested 1,000 matches have been collected.** The latest UI/API findings and limitations are in [historical data endpoint research](docs/historical-data-endpoint-research.md).
- Published Decimal Data website terms prohibit automated scraping, extraction and bulk downloads without prior written consent, and state demo credentials do not grant production API/feed access. See [API access and permission requirements](docs/API_ACCESS.md).

## Repository tools

- `tools/inspect_widget_network.py`: diagnostic browser capture utility. Use it only within provider-approved test/demo scope and applicable written permission.
- `tools/collect_authorized_api.py`: generic collector for an officially documented, contract-authorized API. It has no vendor endpoint guesses and caps each run at 1,000 matches.
- `schemas/match-record.schema.json`: normalized target schema.
- `samples/quantum-match-306635.json`: one exploratory sample with reconciliation warnings.
- `tools/validate_sample.py`: sample integrity report.
- `docs/historical-data-endpoint-research.md`: completed-match UI fields, user-supplied live routes, and the official historical IPL data path.

## Setup on Kali/Linux

```bash
git clone https://github.com/Pratik03538/cricket-on.git
cd cricket-on
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m playwright install chromium
```

For an explicitly authorized API integration, obtain the provider's production guide and written permission first. Copy `api_config.example.json` to local `api_config.json`, fill it only from the official guide, and export the credential as an environment variable. Never commit API credentials or the local config.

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
