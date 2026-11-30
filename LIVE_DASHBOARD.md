# Quantum Cricket Live Center

The PyCharm-ready multi-format dashboard source package is in
[`live_dashboard/`](live_dashboard/). It provides one animated screen for 1-over,
5-over and 20-over match cards, filters/search, a FastAPI backend, browser
WebSocket updates, local model inference slots and a provider adapter that stays
disabled until the required written-permission gate and provider-approved feed
configuration are present.

## Pull the feature branch

```bash
git fetch origin
git checkout feature/live-multiformat-dashboard
git pull
```

Then extract `live_dashboard/live_dashboard_bundle.zip` into a working folder
(e.g. `live_dashboard/app`) and open that folder in PyCharm. Follow its README.
The source archive intentionally excludes provider data, `.env` credentials and
trained model weights. The local training command is documented inside the app.

The default `PREVIEW MODE` is synthetic and clearly labelled as not live. Real
provider requests remain disabled until written permission and the official
production integration contract are in place. Do not infer access permission
from a previously reachable diagnostic endpoint.
