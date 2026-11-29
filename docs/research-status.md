# Intelligent Cricket / Decimal Cricket source research

Last checked: 2026-11-29

## Public game categories observed

The public Game Type dropdown exposed:

| Category | UI key |
|---|---|
| Big Hitters | `VRBHT` |
| eCricket | `ECRIC` |
| Hit or Miss | `HOM` |
| Quantum Cricket | `QUANTUM` |
| Quantum Kabaddi | `VRKBD` |

Status options observed: All, Match Complete (Event Closed), Match in Progress.

## Formats observed in Quantum Cricket

| Tournament | Displayed format |
|---|---:|
| Turbo Classic Legends 2026 | 1 over |
| Turbo Classic 2026 | 1 over |
| Fast 5 World Legends 2026 | 5 overs |
| Fast 5 International 2026 | 5 overs |

The examples above are not 20-over matches.

## eCricket listing and widget

The first 20 completed cards inspected were Virtual E-Cricket / eIPL. Cards displayed `0/0 ovs.`; that notation and low totals did not establish a standard T20 format.

Example page:
`https://intelligentcricket.com/games/scoreboard-demo?id=88012ECRIC2026`

The parent page showed “eIPL Match 88012 from Virtual E-Cricket”, date 28/11/2026, time 10:59. Its embedded iframe was:
`https://widget.decimalcricket.net/?id=88012ECRIC2026`

Remote browser inspection of the parent page and iframe showed “Please select a game”. No interactive selector, scorecard, script bundle or usable XHR/fetch endpoint could be captured in that session. No public API route was verified.

## Official Decimal Data product and access terms

Decimal Data's official scoring product page says its scoring data includes scorecards, scoregrids, live statistics, commentary, charts and player/team/venue statistics, delivered through API and embeddable widgets. It directs prospective users to request a demo and integration guide. It does not publish a self-service endpoint specification on that page.

Published Decimal Data website terms (last updated 15 September 2026) prohibit robots, crawlers, automated extraction and bulk downloading of website content without prior written consent. They also state evaluation/demo credentials do not grant production data feed or API rights; those require a separate agreement and authentication. See [API access and permission requirements](API_ACCESS.md).

## Known Quantum scorecard sample

- Match ID: `306635QUANTUM2026`
- Competition: Turbo Classic 2026.192
- Visible match number: 163
- Teams: Bengaluru (V) and Gujarat (V)
- Venue: M. Chinnaswamy Stadium
- Scorecard: Bengaluru 18/1; Gujarat 13/2

The extracted first-over delivery runs did not reconcile with the scorecard total; the page also omitted date, toss, result, partnerships and detailed fall of wickets. Treat it as an exploratory sample, not a validated canonical record.

## API and 1,000-match status

**No production API endpoint has been confirmed. No 1,000-match dataset has been collected.** The authorized collector and config template are committed, but intentionally contain no guessed vendor route. Collection can begin after the provider supplies written permission, production API docs, auth details, list/detail endpoints, pagination contract and applicable usage limits.
