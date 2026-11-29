# API access and permission requirements

## Official product

Decimal Data's official scoring-data page advertises API and embeddable-widget delivery for scorecards, scoregrids, live statistics, commentary, scoring charts and player/team/venue statistics:

https://www.decimaldatagroup.com/scoring-data

The page offers a demo and an integration guide by enquiry. It does not publish endpoint paths, pagination parameters or production API credentials.

## Published website terms

Decimal Data's Terms of Website Use (last updated 15 September 2026) cover its website and related pages, demos, product views and content. Section 1 says users must not copy, scrape, extract, republish, download in bulk or use robots/crawlers/data-mining/automated means to access, monitor, copy or extract content without prior written consent. Section 2 says evaluation/demo credentials do not grant production services, data feeds or API access; those require a separate agreement and separate authentication credentials.

Terms: https://www.decimaldatagroup.com/terms-of-use

This repository therefore does not implement a scraper for the public website or reverse-engineer private widget calls. The diagnostic utility is for provider-approved test/demo scope only.

## Required before collecting the first 1,000 matches

Obtain from Decimal Data / Intelligent Cricket:
1. Written permission covering the requested 1,000-match historical extraction and intended retention/use.
2. The production API integration guide and an appropriate API agreement.
3. Production API credentials and supported authentication method.
4. Official match-list and match-detail endpoints, response examples and JSON paths.
5. Pagination mode/parameters, completed-match filters, sorting/order semantics and rate limits.
6. Confirmation that virtual cricket/eIPL/Quantum matches are included in the licensed coverage and that local dataset storage is permitted.

Do not use evaluation/demo credentials as production credentials and do not put credentials in GitHub.

## Authorized collector

The generic collector is `tools/collect_authorized_api.py`. It supports documented offset, page or cursor pagination and bearer/header/no-auth modes, with the chosen values supplied by the official integration guide. It uses environment variables for credentials, a default concurrency of two, retries/backoff, raw JSON storage and a hard cap of 1,000 records per run.

Template: `api_config.example.json`

After receiving the official guide:
- Copy the template to `api_config.json` (already git-ignored).
- Replace all `REPLACE` values based on the guide.
- Export `DECIMAL_API_TOKEN` or the configured environment variable.
- Confirm written permission, then run with `--authorized --limit 1000`.

No data is collected by this repository until those conditions are met.
