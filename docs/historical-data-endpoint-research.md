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

The `match_in_progress: "true"` example is specifically for live fixtures. It does not establish the completed-match filter value, historical retention window, or whether fixture-list responses include scorecard/delivery payloads.

### Live WebSocket

```
wss://feed-widget.decimalcricket.net/isbd/{MATCH_ID}/intelligentcricket.com/external
```

Example match ID supplied: `290288QUANTUM2026`.

The reported feed fields include `overs`, `inns1`, `inns2`, `bat_now` and `bowl_now`. The WebSocket route is a live-feed path; it is not evidence of a historical archive endpoint or replay capability.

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

**Important limitation:** the browser inspection environment could read visible UI fields but could not inspect DevTools network traffic. It did not expose HTTP methods, request bodies, response JSON keys, pagination, or a historical scorecard endpoint. These page URLs are not API endpoints.

A direct POST probe from the research container was blocked by DNS resolution, so the user-supplied fixture endpoint and WebSocket have not been independently tested here.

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

As of 2026-11-29, **no completed-match historical API endpoint or replay endpoint has been verified** for Intelligent Cricket / Decimal from public technical documentation or the one-match UI inspection.

Do not assume that:

1. `getFixtureList` with an unverified `match_in_progress` value returns the complete archive.
2. The live WebSocket can replay completed matches.
3. The completed-match page URL is itself a JSON API.
4. The Quantum virtual-cricket feed and real-world IPL historical match data are the same dataset.

## Next data-access request

Ask Decimal Data / Intelligent Cricket for either a licensed historical data export or the production API guide for completed matches. The request should specify:

- IPL seasons/competitions and match count required (start with 1,000 completed matches).
- Raw delivery sequence: innings, over, ball, event timestamp, batter, bowler, runs, extras, wicket/dismissal and score state after each delivery.
- Match metadata: match ID, season, competition, teams, venue, date, format, innings status and final result.
- Whether the API includes abandoned/no-result/super-over records and corrected final scorecards.
- List/detail endpoints, auth, pagination/cursors, sort order, rate limits and historical retention.
- Permission to store the raw response locally and whether it can be committed or redistributed. Keep odds out of scope unless separately needed.

Until the provider documents or authorizes the historical source, this repo should keep the collector generic and must not guess private endpoint paths or bulk-download from public website pages.
