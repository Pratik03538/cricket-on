# Historical and completed-match API discovery

Last verified: 2026-11-30

## Scope

This investigation is limited to raw cricket match data. It does not reuse Decimal's models, prediction logic, front end or UI.

## Endpoints supplied for the QUANTUM workflow

### Fixture list — independently verified by Python/GitHub Actions

```http
POST https://www.intelligentcricket.com/api/db/getFixtureList
Content-Type: application/json
Origin: https://www.intelligentcricket.com
```

Payload shape:

```json
{
  "match_type": "QUANTUM",
  "match_in_progress": "true",
  "page": 1,
  "per_page": 10
}
```

The Python probe tested both string values of `match_in_progress`, using page 1 and 10 records per request. See the exact results below.

### Live WebSocket — independently connected

```
wss://feed-widget.decimalcricket.net/isbd/{MATCH_ID}/intelligentcricket.com/external
```

The GitHub Actions probe successfully connected to this path for live match `306749QUANTUM2026`, using the supplied Intelligent Cricket origin. It received one JSON message.

## Successful GitHub Actions probe (2026-11-30)

- Workflow: [Probe Intelligent Cricket QUANTUM API #1](https://github.com/Pratik03538/cricket-on/actions/runs/46367326995)
- Commit: `3b567bd243d3da11f6bdabdd6548baae660cb6e9`
- Run result: success
- Raw JSON artifact: [quantum-api-probe-46367326995](https://github.com/Pratik03538/cricket-on/actions/runs/46367326995/artifacts/15353006627)
- Artifact expires: 2026-12-07 (7-day retention configured)

### Fixture request A — `match_in_progress="true"`

- HTTP status: `200`
- Response content type: `application/json; charset=utf-8`
- Response bytes: 7,378
- JSON structure: `$.data.matches`
- `data.totals`: `match_count=10`, `page=1`, `total_matches=128`, `total_pages=13`
- Sample page status distribution: 8 `Match in Progress - Match Stable`, 2 `Match in Progress - Ball in Progress`

First record:

- Match ID: `306749QUANTUM2026`
- Match: Chennai (V) v Gujarat (V), Turbo Classic 2026.192 Match 277
- Venue: MA Chidambaram Stadium

This confirms the supplied value `"true"` returns live fixtures in the tested request.

### Fixture request B — `match_in_progress="false"`

- HTTP status: `200`
- Response content type: `application/json; charset=utf-8`
- Response bytes: 7,439
- JSON structure: `$.data.matches`
- `data.totals`: `match_count=10`, `page=1`, `total_matches=219607`, `total_pages=21961`
- All 10 records on the sampled first page had status `Match Complete`

Examples from page 1:

- `306748QUANTUM2026`: Mumbai (V) v Delhi (V), Turbo Classic 2026.192 Match 276
- `307746QUANTUM2026`: RCB Legends (V) v DC Legends (V), Turbo Classic Legends 2026.123 Match 286
- `307745QUANTUM2026`: KKR Legends (V) v CSK Legends (V), Turbo Classic Legends 2026.123 Match 285
- `306747QUANTUM2026`: Hyderabad (V) v Lucknow (V), Turbo Classic 2026.192 Match 275

This verifies that `"false"` returns completed matches in the tested sample. The reported total is 219,607 matching Quantum fixtures, but this probe fetched only the first 10. It did not paginate or download 1,000 matches.

### Fixture record fields observed

The fixture objects contain:

- `match_id`
- `match_name`
- `status`
- `competition`
- `tier`
- `category`
- `invenuescoring`
- `match_start`
- `match_end`
- `last_updated`
- `teamone`
- `teamtwo`
- `homPlayers`
- `vrbht`
- `error`
- `isEventFulfilled`

The sampled completed fixture records had `teamone` and `teamtwo` objects with zero runs/wickets/overs and empty `homPlayers`/`vrbht` arrays. Thus this fixture response is useful for match IDs, titles, status, competition and timing, but it did **not** provide usable final scorecards or delivery history in the sampled records.

### WebSocket first message — live match `306749QUANTUM2026`

- Connection: successful
- Message format: JSON
- Top-level keys: `feed_id`, `server_time`, `last_update`, `event`, `msg_type`, `state`
- `event` keys: `custom`, `event_description`, `event_importance`, `match_id`, `score`, `scoreboard`, `scoreline`

The first event contained:

- `event_description`: `Match in Progress - Match Stable`
- `scoreline`: `Gujarat (V) are 0 for 1, from 0.1 overs`
- `score`: delivery/event entries with `ball`, `modified`, `priority`, `result`, `runs`, `timestamp`
- `scoreboard`: a list of name/value pairs, including current batting team/innings, runs, wickets, overs, batter names, bowler, previous innings and per-innings values such as `runs.1`, `wkts.1`, `overs.1`, `batting.1` and `bowling.1`

Important: this first message did **not** contain top-level `overs`, `inns1`, `inns2`, `bat_now` or `bowl_now`. The actual wire shape observed is `event.score` plus `event.scoreboard` and `event.scoreline`. The user-supplied field names may refer to a different message type or later update; this one-message probe does not rule that out.

The WebSocket check was for a live match only. It does not prove that completed matches can be replayed from this feed.

## One completed-match UI inspection

Using the public website's normal UI, one completed Quantum match was opened:

- Match: Turbo Classic 2026.192, Match 172
- Match ID: `306644QUANTUM2026`
- Teams: Kolkata (V) vs Delhi (V)
- Venue: Eden Gardens
- Page: https://www.intelligentcricket.com/games/completed-game?id=306644QUANTUM2026&page=1

The public UI exposes batting player/runs/balls/fours/sixes/strike rate, bowling player/overs/runs/wickets/wides/no-balls, and an over/ball grid. This confirms the fields exist in the UI, not a documented JSON endpoint.

Observed public pages:

- Quantum listing: https://www.intelligentcricket.com/games/games-page?gameType=QUANTUM
- Completed match page: `/games/completed-game?id={MATCH_ID}&page=1`
- Live match page: `/games/scoreboard-demo?id={MATCH_ID}&page=1`


## Completed-match WebSocket diagnostic (2026-11-30)

One completed match from the 100-fixture sample was tested using the user-supplied WebSocket route only:

- Match ID: `306749QUANTUM2026`
- WebSocket handshake: connected
- `event_description`: `Match Complete - Chennai (V) won by 4 runs`
- `scoreline`: `Gujarat (V) are 11 for 2, from 1.0 overs`
- Previous innings in scoreboard: 15 runs, 0 wickets, 1 over
- Current innings: 11 runs, 2 wickets, 1 over
- Winner: Chennai (V)
- Scoreboard array: 46 name/value entries
- Score-event array: only 4 entries in the captured message, with ball identifiers `0.30003` through `0.60006`

The 46 scoreboard entries contain current innings summary, two batter names/runs/strike values, both innings' runs/wickets/overs, team names and winner. This message did not provide a complete batting card, bowler figures, extras, dismissal/fall-of-wicket table, or the full delivery sequence for both innings. The first two balls and the first innings' individual balls are not present in this captured `event.score` array.

Two subsequent messages were of type `match_update` and `lineups`; this probe recorded only their top-level keys, not full payloads.

Diagnostic workflow:
https://github.com/Pratik03538/cricket-on/actions/runs/46369026786

Diagnostic artifact (7-day retention):
https://github.com/Pratik03538/cricket-on/actions/runs/46369026786/artifacts/15353886374

**Conclusion:** the supplied WebSocket returns a completed-match summary and a partial ball-event list for this one tested match. It is not yet proven to provide a full historical scorecard or complete ball-by-ball archive.

## Bulk extraction permission

Decimal Data's published Terms of Website Use (last updated 15 September 2026) prohibit automated access/extraction and bulk downloads of website content without prior written consent. They also state that evaluation/demo credentials do not grant production feed/API access; production feeds/APIs require a separate agreement and authentication. See: https://www.decimaldatagroup.com/terms-of-use

Until the provider's written permission and the documented historical/detail API contract are available, do not automate the same feed over all 100 IDs or publish bulk match data. The current work is limited to a single-match diagnostic.

## Official historical IPL data route

Decimal Data's official historical cricket data page advertises timestamped ball-by-ball history and explicitly lists IPL coverage:

https://www.decimaldatagroup.com/historical-cricket-data-and-odds

The page describes a scoped historical export, not a public self-service REST endpoint or a documented pagination contract. Its separate scoring-data product advertises scorecards, scoregrids, live statistics and commentary through API/widgets:

https://www.decimaldatagroup.com/scoring-data

## Current conclusion

1. The fixture endpoint is confirmed working from GitHub Actions.
2. `match_in_progress="true"` returns live fixtures (128 total in the observed snapshot).
3. `match_in_progress="false"` returns completed fixtures (219,607 total in the observed snapshot; first page sample was 10/10 complete).
4. The fixture records are metadata-only in the sampled responses; they do not include useful scorecards or ball-by-ball records.
5. The live WebSocket connects and returns useful event/scoreboard updates, but the first message shape differs from the field names initially expected.
6. **No completed-match scorecard/detail or ball-by-ball history endpoint has been confirmed yet.** No 1,000-match ball-by-ball dataset has been downloaded.

The next focused discovery is to inspect one completed match's supported public scorecard/data path and determine whether the same WebSocket returns a terminal state for completed match IDs. Do not guess private endpoint paths or mass-download website content. Use provider-documented/authorized access for historical bulk extraction.
