# Live multi-format cricket dashboard

The PyCharm project is in live_dashboard/. It supports a single-screen 1-over,
5-over and 20-over Quantum match board, paginated fixture discovery, per-match
WebSocket score updates, freshness filtering, original Intelligent Cricket
scorecard embeds and a local six-model XGBoost winner predictor.

This repository's live dashboard is configured for the Intelligent Cricket
site owner's own Quantum feed. Owner mode is enabled by default
(`IC_OWNER_MODE=YES`); the app still validates HTTPS/WSS endpoints and only
marks a match as streaming after it receives an actual score event.

Follow [live_dashboard/README.md](live_dashboard/README.md) for PyCharm setup,
local model installation, owner-mode configuration and troubleshooting.

Synthetic preview cards are only shown when `DEMO_MODE=1`. In normal mode
(`DEMO_MODE=0`), the dashboard connects to the configured Intelligent Cricket
Quantum fixture and score feeds. A connected dashboard WebSocket alone is not
proof that the upstream provider feed is streaming.
