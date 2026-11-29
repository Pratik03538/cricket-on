# Historical and completed-match API discovery

Last checked: 2026-11-29

## Scope

This investigation is limited to raw cricket match data. It does not reuse Decimal's models, prediction logic, front end or UI.

## Endpoints supplied for the QUANTUM live workflow

The following routes and request format were supplied in the project conversation. They are recorded as **user-supplied and not independently verified from this runtime**.

### Fixture list

```http
POST https://www.intelligentcricket.com/api/db/getFixtureList
Content-Type: application/json
Origin: https://www.intelligentcricket.com
```

Example payload supplied:

```json
{
  "match_type": "QUANTUM",
  "match_in_progress": "true",
  "page": 1,
  "per_page": 100
}
```

The new Python probe tests the supplied route with both `match_in_progress="true"` and `"false"`, but limits each call to page 1 and 10 records. `false` is a hypothesis for non-live fixtures only; even a successful response would not alone establish that all records are completed matches or that an archive is available.

### Live WebSocket

```
wss://feed-widget.decimalcricket.net/isbd/{MATCH_ID}/intelligentcricket.com/external
```

Example match ID supplied: `290288QUANTUM2026`.

The reported feed fields include `overs`, `inns1`, `inns2`, `bat_now` and `bowl_now`. The WebSocket route is a live-feed path; it is not evidence of a historical archive endpoint or replay capability.

## Python probe execution result in the assistant runtime

On 2026-11-29, the Python probe attempted these two single-page requests:

- `match_in_progress="true"`, page 1, `per_page=10`
- `match_in_progress="false"`, page 1, `per_page=10`

Both failed before receiving an HTTP response with `NameResolutionError` for `www.intelligentcricket.com` (temporary DNS resolution failure). Therefore no API status code, response JSON, match list, or completed filter behavior was observed. This is a network restriction in that execution environment, **not evidence that the endpoint is down or returns HTTP 400**.

Run the same check from the user's Kali environment:

```bash
python tools/probe_quantum_api.py
python tools/probe_quantum_api.py --websocket
```

The second command additionally connects to the supplied live WebSocket for the first match ID extracted from the live fixture response and reads at most one message.

## One completed-match UI inspection

Using the public website's normal UI, one completed Quantum match was opened:

- Match: Turbo Classic 2026.192, Match 172
- Match ID: `306644QUANTUM2026`
- Teams: Kolkata (V) vs Delhi (V)
- Venue: Eden Gardens
- Page: https://www.intelligentcricket.com/games/completed-game?id=306644QUANTUM2026&page=1

The public UI exposes these fields:

- Batting: player, runs, balls, fours, sixes, strike rate.
- Bowling: player, overs, runs, wickets, wides, no-balls.
- Over/ball grid: over number, bowler, individual ball outcomes, runs in over, innings total, wickets in over.
- A `VIEW SCOREGRID` control opens the scoregrid overlay.

Observed public page routes:

- Quantum listing: https://www.intelligentcricket.com/games/games-page?gameType=QUANTUM
- Completed match page: `/games/completed-game?id={MATCH_ID}&page=1`
- Live match page: `/games/scoreboard-demo?id={MATCH_ID}&page=1`

The UI inspection environment could read visible fields but could not inspect DevTools network traffic. It did not expose HTTP methods, request bodies, response JSON keys, pagination, or a historical scorecard endpoint. These page URLs are not API endpoints.

## Official historical IPL data route

Decimal Data's official historical cricket data page advertises:

- Timestamped ball-by-ball history (to millisecond precision).
- Aligned historical odds and probabilities.
- Coverage across formats and competitions, explicitly including IPL.
- A structured, model-ready historical data export scoped to the customer's needs.

Source: https://www.decimaldatagroup.com/historical-cricket-data-and-odds

The page describes a **scoped historical export by enquiry**, not a public self-service REST endpoint or a documented pagination contract. This is currently the clearest official route for completed IPL ball-by-ball history.

Decimal's separate scoring-data product advertises scorecards, scoregrids, live statistics and commentary through API and widgets, with integration details supplied by enquiry:

https://www.decimaldatagroup.com/scoring-data

## Finding

As of 2026-11-29, **no completed-match historical API endpoint or replay endpoint has been verified** for Intelligent Cricket / Decimal from public technical documentation, Python requests, or the one-match UI inspection.

Do not assume that:

1. `getFixtureList` with `match_in_progress="false"` returns the complete archive.
2. The live WebSocket can replay completed matches.
3. The completed-match page URL is itself a JSON API.
4. The Quantum virtual-cricket feed and real-world IPL historical match data are the same dataset.

## Next data-access request

If the official Python fixture route returns completed matches, the next required step is to confirm whether it includes delivery history or only fixture metadata. Do not infer a detail endpoint from page URLs or guess private routes. Request official technical documentation for completed scorecards and ball-by-ball history.

Any historical download should use documented endpoints and permissions. The 1,000-match collector remains separate and should not run until the provider confirms historical access and permitted data retention/usage.
