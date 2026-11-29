#!/usr/bin/env python3
"""Capture public network activity for an Intelligent Cricket match page.

This utility is intentionally discovery-only:
- visits one public match page;
- records requests/responses (including iframe traffic);
- saves JSON response bodies after redacting common secret fields;
- records frames, scripts, performance resource URLs and rendered text;
- never saves cookies, request headers, auth headers or POST bodies.

It does not guess API routes or make bulk requests.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from playwright.sync_api import (
    TimeoutError as PlaywrightTimeoutError,
    sync_playwright,
)

SENSITIVE_KEY = re.compile(
    r"(authorization|access.?token|refresh.?token|id.?token|api.?key|"
    r"secret|password|passwd|session|cookie|signature|sig|jwt|credential)",
    re.IGNORECASE,
)
MAX_JSON_BODY_BYTES = 2 * 1024 * 1024
MAX_JSON_RESPONSES = 300


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def safe_url(value: str) -> str:
    """Keep useful query structure while redacting credential-like values."""
    try:
        parts = urlsplit(value)
        query = []
        for key, val in parse_qsl(parts.query, keep_blank_values=True):
            query.append((key, "[REDACTED]" if SENSITIVE_KEY.search(key) else val))
        return urlunsplit(
            (parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment)
        )
    except Exception:
        return "<unparseable-url>"


def scrub(value: Any) -> Any:
    """Recursively redact sensitive JSON keys before writing response bodies."""
    if isinstance(value, dict):
        cleaned = {}
        for key, item in value.items():
            if SENSITIVE_KEY.search(str(key)):
                cleaned[str(key)] = "[REDACTED]"
            else:
                cleaned[str(key)] = scrub(item)
        return cleaned
    if isinstance(value, list):
        return [scrub(item) for item in value]
    if isinstance(value, str):
        # Avoid persisting bearer-style values accidentally embedded in strings.
        value = re.sub(
            r"(?i)\b(bearer)\s+[A-Za-z0-9._~+/-]+=*",
            r"\1 [REDACTED]",
            value,
        )
    return value


def write_json(path: Path, payload: Any) -> None:
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, default=str) + "\n",
        encoding="utf-8",
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Capture public match-page/iframe network metadata for API discovery."
    )
    parser.add_argument(
        "--match-url",
        default=(
            "https://intelligentcricket.com/games/completed-game"
            "?id=306635QUANTUM2026&page=1"
        ),
        help="One public match-detail URL to inspect.",
    )
    parser.add_argument("--out", default="captures", help="Output directory.")
    parser.add_argument(
        "--wait-seconds",
        type=float,
        default=12.0,
        help="Extra time after page load for public widgets to initialize.",
    )
    parser.add_argument(
        "--headed",
        action="store_true",
        help="Show Chromium so you can observe widget initialization.",
    )
    parser.add_argument(
        "--channel",
        default=None,
        help="Optional installed browser channel, for example chromium or chrome.",
    )
    args = parser.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    events: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    json_response_count = 0
    response_body_path = out_dir / "json-responses.jsonl"
    network_path = out_dir / "network.jsonl"

    def add_event(event: dict[str, Any]) -> None:
        event["captured_at"] = utc_now()
        events.append(event)

    def on_request(request: Any) -> None:
        add_event(
            {
                "event": "request",
                "url": safe_url(request.url),
                "method": request.method,
                "resource_type": request.resource_type,
                "is_navigation": request.is_navigation_request(),
                "post_data_present": bool(request.post_data),
                "post_data_length": len(request.post_data or ""),
            }
        )

    def on_request_failed(request: Any) -> None:
        add_event(
            {
                "event": "request_failed",
                "url": safe_url(request.url),
                "method": request.method,
                "resource_type": request.resource_type,
                "failure": request.failure,
            }
        )

    def on_response(response: Any) -> None:
        nonlocal json_response_count
        request = response.request
        try:
            headers = response.all_headers()
            content_type = headers.get("content-type", "")
        except Exception:
            content_type = ""

        add_event(
            {
                "event": "response",
                "url": safe_url(response.url),
                "method": request.method,
                "resource_type": request.resource_type,
                "status": response.status,
                "content_type": content_type,
                "ok": response.ok,
            }
        )

        looks_json = (
            "json" in content_type.lower()
            or request.resource_type in ("xhr", "fetch")
            and response.status == 200
        )
        if not looks_json or json_response_count >= MAX_JSON_RESPONSES:
            return

        try:
            raw = response.body()
            if len(raw) > MAX_JSON_BODY_BYTES:
                add_event(
                    {
                        "event": "json_body_skipped",
                        "url": safe_url(response.url),
                        "reason": "body_over_size_limit",
                        "bytes": len(raw),
                    }
                )
                return
            decoded = raw.decode("utf-8", errors="replace")
            try:
                parsed = json.loads(decoded)
                body: Any = scrub(parsed)
                body_format = "json"
            except json.JSONDecodeError:
                # XHR/fetch text may be useful for detecting a schema, but keep it
                # bounded and redact bearer strings before writing.
                body = scrub(decoded[:200_000])
                body_format = "text"
            record = {
                "url": safe_url(response.url),
                "status": response.status,
                "content_type": content_type,
                "resource_type": request.resource_type,
                "format": body_format,
                "body": body,
            }
            with response_body_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
            json_response_count += 1
        except Exception as exc:
            errors.append(
                {
                    "stage": "capture_response_body",
                    "url": safe_url(response.url),
                    "error": type(exc).__name__,
                }
            )

    print(f"[+] Target: {args.match_url}")
    print(f"[+] Output: {out_dir.resolve()}")

    try:
        with sync_playwright() as playwright:
            launch_args: dict[str, Any] = {
                "headless": not args.headed,
                "args": ["--disable-dev-shm-usage", "--no-sandbox"],
            }
            if args.channel:
                launch_args["channel"] = args.channel

            browser = playwright.chromium.launch(**launch_args)
            context = browser.new_context(
                viewport={"width": 1440, "height": 1000},
                ignore_https_errors=False,
            )
            page = context.new_page()
            page.on("request", on_request)
            page.on("requestfailed", on_request_failed)
            page.on("response", on_response)
            page.on(
                "pageerror",
                lambda exc: errors.append(
                    {"stage": "pageerror", "error": str(exc)[:1000]}
                ),
            )

            try:
                page.goto(args.match_url, wait_until="domcontentloaded", timeout=60_000)
            except PlaywrightTimeoutError:
                errors.append({"stage": "navigation", "error": "domcontentloaded_timeout"})

            try:
                page.wait_for_load_state("networkidle", timeout=15_000)
            except PlaywrightTimeoutError:
                pass

            page.wait_for_timeout(max(0, int(args.wait_seconds * 1000)))

            frame_records: list[dict[str, Any]] = []
            script_records: list[dict[str, Any]] = []
            resource_records: list[dict[str, Any]] = []

            for frame in page.frames:
                frame_info: dict[str, Any] = {
                    "name": frame.name,
                    "url": safe_url(frame.url),
                    "is_main_frame": frame == page.main_frame,
                }
                try:
                    frame_info["body_text"] = frame.locator("body").inner_text(timeout=5_000)[:30_000]
                    frame_info["scripts"] = frame.locator("script[src]").evaluate_all(
                        "(els) => els.map(e => e.src)"
                    )
                    frame_info["performance_resources"] = frame.evaluate(
                        "() => performance.getEntriesByType('resource').map(e => e.name)"
                    )
                except Exception as exc:
                    frame_info["inspection_error"] = type(exc).__name__
                frame_records.append(frame_info)

            try:
                script_records = page.locator("script[src]").evaluate_all(
                    "(els) => els.map(e => ({src: e.src, type: e.type || null}))"
                )
            except Exception:
                pass

            try:
                resource_records = page.evaluate(
                    "() => performance.getEntriesByType('resource').map(e => ({"
                    "name:e.name, initiatorType:e.initiatorType, duration:e.duration, "
                    "transferSize:e.transferSize}))"
                )
            except Exception:
                pass

            try:
                body_text = page.locator("body").inner_text(timeout=5_000)
            except Exception:
                body_text = ""

            try:
                page.screenshot(path=str(out_dir / "match-page.png"), full_page=True)
            except Exception as exc:
                errors.append({"stage": "screenshot", "error": type(exc).__name__})

            summary = {
                "captured_at": utc_now(),
                "target_url": safe_url(args.match_url),
                "final_url": safe_url(page.url),
                "page_title": page.title(),
                "main_page_text": body_text[:50_000],
                "frames": frame_records,
                "scripts": script_records,
                "performance_resources": resource_records,
                "network_event_count": len(events),
                "json_or_xhr_response_count": json_response_count,
                "errors": errors,
                "notes": [
                    "No cookies, request headers, authorization headers or POST bodies are stored.",
                    "Common secret-like URL parameters and JSON keys are redacted.",
                    "A response is not considered a usable API until its schema and pagination are manually verified.",
                ],
            }

            browser.close()

    except Exception as exc:
        summary = {
            "captured_at": utc_now(),
            "target_url": safe_url(args.match_url),
            "fatal_error": f"{type(exc).__name__}: {exc}",
            "network_event_count": len(events),
            "json_or_xhr_response_count": json_response_count,
            "errors": errors,
        }
        write_json(out_dir / "summary.json", summary)
        print(json.dumps(summary, indent=2))
        return 2

    with network_path.open("w", encoding="utf-8") as handle:
        for event in events:
            handle.write(json.dumps(event, ensure_ascii=False, default=str) + "\n")

    write_json(out_dir / "summary.json", summary)

    print("\n=== CAPTURE SUMMARY ===")
    print(json.dumps(
        {
            "final_url": summary.get("final_url"),
            "title": summary.get("page_title"),
            "frames": [
                {"url": item.get("url"), "name": item.get("name")}
                for item in summary.get("frames", [])
            ],
            "scripts": summary.get("scripts", []),
            "network_event_count": len(events),
            "json_or_xhr_response_count": json_response_count,
            "outputs": [
                str(network_path),
                str(response_body_path),
                str(out_dir / "summary.json"),
                str(out_dir / "match-page.png"),
            ],
        },
        indent=2,
    ))

    if json_response_count == 0:
        print(
            "\n[!] No JSON/XHR response bodies were captured. "
            "Check summary.json for widget frames and JavaScript errors."
        )
    print("\n[+] Capture complete. Review output locally before sharing.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
