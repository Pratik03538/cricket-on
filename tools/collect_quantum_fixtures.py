#!/usr/bin/env python3
"""Save one page of 100 completed QUANTUM fixture records as raw JSON.

This is a single bounded POST request to the user-supplied fixture endpoint.
It does not paginate, fetch match details, connect to WebSockets, or scrape pages.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

URL = "https://www.intelligentcricket.com/api/db/getFixtureList"
ORIGIN = "https://www.intelligentcricket.com"
SECRET_KEY = re.compile(
    r"(authorization|access.?token|refresh.?token|api.?key|secret|password|"
    r"session|cookie|credential)",
    re.I,
)


def redact(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            str(k): "[REDACTED]" if SECRET_KEY.search(str(k)) else redact(v)
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [redact(v) for v in value]
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--per-page", type=int, default=100)
    parser.add_argument("--timeout", type=float, default=25.0)
    parser.add_argument("--out", default="captures")
    args = parser.parse_args()

    if not 1 <= args.per_page <= 100:
        parser.error("--per-page must be between 1 and 100")
    if not 3 <= args.timeout <= 60:
        parser.error("--timeout must be between 3 and 60 seconds")

    payload = {
        "match_type": "QUANTUM",
        "match_in_progress": "false",
        "page": 1,
        "per_page": args.per_page,
    }
    headers = {
        "Accept": "application/json, text/plain, */*",
        "Content-Type": "application/json",
        "Origin": ORIGIN,
        "Referer": ORIGIN + "/games",
        "User-Agent": "cricket-on-fixture-export/1.0",
    }

    print(f"[+] Requesting completed QUANTUM fixtures: page=1, per_page={args.per_page}")
    started = time.monotonic()
    try:
        response = requests.post(URL, json=payload, headers=headers, timeout=args.timeout)
        response.raise_for_status()
    except requests.RequestException as exc:
        print(f"[!] Request failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2

    try:
        body = response.json()
    except requests.JSONDecodeError:
        print(f"[!] Expected JSON, received {response.headers.get('Content-Type')}", file=sys.stderr)
        print(response.text[:1500], file=sys.stderr)
        return 3

    data = body.get("data") if isinstance(body, dict) else None
    matches = data.get("matches") if isinstance(data, dict) else None
    totals = data.get("totals", {}) if isinstance(data, dict) else {}
    if not isinstance(matches, list):
        print("[!] Response does not contain data.matches array.", file=sys.stderr)
        print(json.dumps(redact(body), ensure_ascii=False)[:3000], file=sys.stderr)
        return 4

    status_counts = Counter(
        str(item.get("status", "MISSING")) for item in matches if isinstance(item, dict)
    )
    complete_count = sum(
        1 for item in matches
        if isinstance(item, dict) and str(item.get("status", "")).strip().lower() == "match complete"
    )
    sample_ids = [
        str(item.get("match_id"))
        for item in matches[:10]
        if isinstance(item, dict) and item.get("match_id") is not None
    ]

    report = {
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "endpoint": URL,
        "request": payload,
        "http": {
            "status": response.status_code,
            "content_type": response.headers.get("Content-Type", ""),
            "response_bytes": len(response.content),
            "elapsed_seconds": round(time.monotonic() - started, 3),
        },
        "result": {
            "records_received": len(matches),
            "records_requested": args.per_page,
            "complete_status_count": complete_count,
            "status_counts": dict(status_counts),
            "reported_totals": totals,
            "sample_match_ids": sample_ids,
        },
        "raw_response": redact(body),
    }

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output = out_dir / f"quantum-completed-fixtures-{len(matches)}-{stamp}.json"
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print(f"[+] HTTP {response.status_code} — received {len(matches)}/{args.per_page} fixtures")
    print(f"[+] Match Complete records: {complete_count}")
    print(f"[+] Status counts: {dict(status_counts)}")
    print(f"[+] Reported total matches: {totals.get('total_matches', 'not supplied')}")
    print(f"[+] Sample IDs: {', '.join(sample_ids[:5])}")
    print(f"[+] Saved full JSON: {output}")

    if len(matches) != args.per_page:
        print("[!] API returned fewer records than requested; inspect the saved JSON.")
        return 5
    if complete_count != len(matches):
        print("[!] Some returned records are not marked Match Complete; inspect status_counts.")
        return 6
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
