# Raw API data contract derived from QuantumCricket Winner Bot V8

Source reviewed: user-supplied `quantumcricket_winner_v8(1).py` (804 lines).

This document records only the source file's **input data requirements**. The model, feature engineering, training, prediction code and output artifacts are not part of this project's data-ingestion scope.

## Important finding: the supplied script does not contain an API

The file makes no HTTP/API/network request and contains no URL, endpoint, API key, SDK or fetch function. It loads an already-created Parquet file:

```
/content/gdrive/MyDrive/QuantumCricket_ValidOnly/quantum_valid_matches.parquet
```

It then reads rows with pandas. Therefore the file cannot reveal the actual API endpoint or the provider's authentication/pagination contract.

## Minimum source fields the script consumes

1. `match_id` — unique match identifier.
2. One of `scoregrid_json` or `detail_response_json` — a JSON object/string or a list of message objects.
3. A message whose `msg_type` or `type` identifies a scoregrid, OR whose data object contains an `overs` key.
4. Within the message's `msg_data` or `data` object: `overs.inns1` and `overs.inns2` arrays.
5. Each over item must expose:
   - over number: `ov`, `over`, or `over_number`;
   - cumulative score: `total`, `team_total`, or `score`;
   - optional wickets: `wkts`, `wickets`, or `wickets_lost`;
   - optional `runs`.

The script uses the latest over's `total` for each innings and reads chase snapshots at overs 10–17. It does **not** consume batting scorecards, bowling scorecards, player biographies, venues, images, UI assets or the vendor's prediction algorithm.

## Expected structure (illustrative shape, not a real API response)

```json
{
  "match_id": "provider-match-id",
  "scoregrid_json": [
    {
      "msg_type": "scoregrid",
      "msg_data": {
        "overs": {
          "inns1": [
            {"ov": 1, "total": 8, "wkts": 0},
            {"ov": 2, "total": 17, "wkts": 0}
          ],
          "inns2": [
            {"ov": 1, "total": 6, "wkts": 1},
            {"ov": 2, "total": 15, "wkts": 1}
          ]
        }
      }
    }
  ]
}
```

Replace illustrative values only with real values returned by the authorized feed. The exact message type and nesting must be confirmed from an official response sample.

## 20-over compatibility warning

The supplied script hardcodes:
- `STAGES = 10..17`;
- `balls_remaining = 120 - stage * 6`;
- a 120-legal-ball innings assumption.

That means it assumes a standard 20-over innings. The Quantum Cricket public examples inspected separately included 1-over Turbo and 5-over Fast 5 competitions. Those must not be silently fed to a 20-over model. The API/feed contract needs to identify match format / overs per innings, or the ingestion layer must retain it so the consuming application can filter correctly.

## Collection scope

The collector for this repository should acquire only the authorized provider API payloads required by the project. It should not import or reproduce any vendor UI, widget, frontend, model, feature engineering or winner-prediction behaviour.

Before collecting 1,000 matches, obtain:
- written permission for historical/bulk data access and retention;
- official production API docs and credentials;
- list/detail paths, pagination contract and rate limits;
- a real sample response proving the fields above are present;
- a confirmed field for match format / overs per innings.

No endpoint names or JSON paths should be guessed from the illustrative structure above.
