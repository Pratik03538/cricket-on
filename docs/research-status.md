# Intelligent Cricket source research

Last checked: 2026-11-29

## Public game categories observed

The Game Type dropdown on the public Games page exposed:

| Category | UI key |
|---|---|
| Big Hitters | `VRBHT` |
| eCricket | `ECRIC` |
| Hit or Miss | `HOM` |
| Quantum Cricket | `QUANTUM` |
| Quantum Kabaddi | `VRKBD` |

Status options observed: All, Match Complete (Event Closed), Match in Progress.

## Formats observed in Quantum Cricket

Examples from the completed Quantum listing:

| Tournament | Displayed format |
|---|---:|
| Turbo Classic Legends 2026 | 1 over |
| Turbo Classic 2026 | 1 over |
| Fast 5 World Legends 2026 | 5 overs |
| Fast 5 International 2026 | 5 overs |

Do not classify these as 20-over matches.

## eCricket listing

The first 20 completed cards inspected were under Virtual E-Cricket / eIPL. The page displayed `0/0 ovs.` for these cards and low totals (roughly 2–26). That listing information is insufficient to classify them as T20. Example card URL:

`https://intelligentcricket.com/games/scoreboard-demo?id=88012ECRIC2026`

The page header showed eIPL, Match 88012 from Virtual E-Cricket, dated 28/11/2026 at 10:59. The embedded iframe was:

`https://widget.decimalcricket.net/?id=88012ECRIC2026`

## Widget inspection result

Remote browser inspection of the direct widget URL showed only “Please select a game”; no interactive selector, scorecard, script tags or XHR/fetch endpoint was visible in that browser session. The main eCricket page is a Next.js shell and the score widget is isolated in the iframe.

Public checks of the widget root, `robots.txt`, `manifest.json`, and likely docs paths such as `/openapi.json` and `/swagger` did not reveal API documentation. The widget robots file did not disallow crawling, but this is not proof that an API exists or grants bulk access.

## Known Quantum scorecard sample

A public completed match page was successfully inspected:

- Match card ID: `306635QUANTUM2026`
- Competition: Turbo Classic 2026.192
- Match number displayed: 163
- Teams: Bengaluru (V) and Gujarat (V)
- Venue: M. Chinnaswamy Stadium
- Scorecard: Bengaluru 18/1; Gujarat 13/2
- Batting/bowling figures and scoregrid events were visible.

Data-quality flags:
- The extracted first over's delivery runs did not reconcile with its displayed over total.
- The detail page did not expose match date, toss, result, partnerships or full fall-of-wickets data.
- The listing notation and extracted scoregrid over blocks were not fully consistent.

Treat this as an exploratory sample only, not a validated canonical record.

## API and 1,000-match status

**No usable public JSON/API endpoint has been confirmed. No bulk data has been collected.** The next diagnostic is to capture actual browser network requests locally with `tools/inspect_widget_network.py`. Do not guess an endpoint or infer a schema from URL patterns.
