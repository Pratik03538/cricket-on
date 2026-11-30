# Authorized API data output

Bulk match datasets are not committed to this repository by default. They may be large and may be subject to provider licensing and redistribution limits.

The authorized collector writes a timestamped directory under this folder containing:
- `list-pages/`: paginated list responses (secret-like response fields redacted);
- `matches/`: one raw list/detail envelope per match;
- `manifest.jsonl`: one status row per match;
- `errors.jsonl`: failed list/detail requests;
- `summary.json`: run counts and API host.

Before running, obtain written permission and official production API credentials/documentation, fill a local `api_config.json` from `api_config.example.json`, export `DECIMAL_API_TOKEN`, then pass `--authorized`. Do not commit the local config or credentials.

## Quantum 10,000-record normalization

Aggregate cleaning metadata is stored in [`quantum-10000-cleaned/`](quantum-10000-cleaned/). The full match-level, player-level and ball-outcome CSVs are intentionally not checked into this public repository. The repository's API access policy requires written provider permission for bulk extraction and redistribution; keep the full export local or in an appropriately authorized private storage location until that permission is confirmed.
