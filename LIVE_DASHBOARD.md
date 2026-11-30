# Live multi-format cricket dashboard

The PyCharm project is in live_dashboard/. It supports a single-screen 1-over,
5-over and 20-over match board, paginated fixture discovery, per-match WebSocket
updates, freshness filtering and a local six-model XGBoost winner predictor.

Follow [live_dashboard/README.md](live_dashboard/README.md) for PyCharm setup,
local model installation and the provider authorization gate.

Default mode is offline and makes no provider requests. A demo login or a
diagnostic endpoint that responds is not production API authorization. Enable
the real provider only after written permission and the approved production
integration guide are available.
