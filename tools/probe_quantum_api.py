#!/usr/bin/env python3
"""Probe only the user-supplied Intelligent Cricket fixture and live-feed APIs.

Makes two small POST calls (match_in_progress='true' and 'false', page=1,
per_page=10). Optionally opens the supplied live WebSocket for the first match
ID found in the live response and reads at most one message. It does not crawl
pages, guess detail/history endpoints, paginate archives, or bulk-download.

Use only where access is permitted. Results are written under captures/
(which is git-ignored).
"""
from __future__ import annotations

import argparse
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

FIXTURE_URL = "https://www.intelligentcricket.com/api/db/getFixtureList"
ORIGIN = "https://www.intelligentcricket.com"
WS_TEMPLATE = (
    "wss://feed-widget.decimalcricket.net/isbd/"
    "{match_id}/intelligentcricket.com/external"
)
SECRET_KEY = re.compile(
    r"(authorization|access.?token|refresh.?token|api.?key|secret|password|"
    r"session|cookie|credential)",
    re.I,
)
ID_KEY = re.compile(r"^(match.?id|fixture.?id|game.?id|event.?id|id)$", re.I)


def redact(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            str(k): "[REDACTED]" if SECRET_KEY.search(str(k)) else redact(v)
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [redact(v) for v in value]
    return value


def find_fixture_arrays(node: Any, path: str = "$", depth: int = 0):
    """Return likely arrays of fixture objects and their JSON paths."""
    if depth > 8:
        return []
    found = []
    if isinstance(node, dict):
        for key, value in node.items():
            child = f"{path}.{key}"
            if isinstance(value, list) and value and all(
                isinstance(item, dict) for item in value[:3]
            ):
                keys = {str(k).lower() for item in value[:3] for k in item}
                score = 1
                if any(ID_KEY.match(k) for k in keys):
                    score += 4
                if any(any(term in k for term in ("team", "name", "status")) for k in keys):
                    score += 1
                found.append((score, child, value))
            found.extend(find_fixture_arrays(value, child, depth + 1))
    elif isinstance(node, list):
        for index, item in enumerate(node[:10]):
            found.extend(find_fixture_arrays(item, f"{path}[{index}]", depth + 1))
    return found


def extract_match_id(record: dict[str, Any]) -> str | None:
    for key, value in record.items():
        if ID_KEY.match(str(key)) and isinstance(value, (str, int)):
            value = str(value).strip()
            if value:
                return value
    return None


def summarize(payload: Any) -> dict[str, Any]:
    keys = list(payload)[:80] if isinstance(payload, dict) else []
    candidates = sorted(find_fixture_arrays(payload), key=lambda x: x[0], reverse=True)
    if not candidates:
        return {
            "top_level_type": type(payload).__name__,
            "top_level_keys": keys,
            "fixture_array_path": None,
            "fixture_count": 0,
            "sample": [],
        }
    score, path, records = candidates[0]
    sample = []
    for item in records[:5]:
        sample.append({
            "match_id": extract_match_id(item),
            "keys": list(item)[:50],
            "metadata": {
                k: v for k, v in item.items()
                if re.search(r"name|team|competition|tournament|status|date|time", str(k), re.I)
                and isinstance(v, (str, int, float, bool, type(None)))
            },
        })
    return {
        "top_level_type": type(payload).__name__,
        "top_level_keys": keys,
        "fixture_array_path": path,
        "fixture_array_confidence_score": score,
        "fixture_count": len(records),
        "sample": sample,
    }


def post_fixtures(session: requests.Session, state: str, timeout: float) -> dict[str, Any]:
    body = {
        "match_type": "QUANTUM",
        "match_in_progress": state,
        "page": 1,
        "per_page": 10,
    }
    started = time.monotonic()
    try:
        response = session.post(
            FIXTURE_URL, json=body, timeout=timeout, allow_redirects=False
        )
        result: dict[str, Any] = {
            "query": body,
            "http_status": response.status_code,
            "elapsed_seconds": round(time.monotonic() - started, 3),
            "content_type": response.headers.get("Content-Type", ""),
            "response_bytes": len(response.content),
        }
        try:
            data = response.json()
            result["summary"] = summarize(data)
            result["response_json"] = redact(data)
        except requests.JSONDecodeError:
            result["body_preview"] = response.text[:2000]
        return result
    except requests.RequestException as exc:
        return {
            "query": body,
            "error_type": type(exc).__name__,
            "error": str(exc)[:1000],
            "elapsed_seconds": round(time.monotonic() - started, 3),
        }


def probe_websocket(match_id: str, timeout: float) -> dict[str, Any]:
    try:
        import websocket
    except ImportError:
        return {"skipped": "Install websocket-client to enable --websocket"}

    ws = None
    try:
        ws = websocket.create_connection(
            WS_TEMPLATE.format(match_id=match_id),
            timeout=timeout,
            origin=ORIGIN,
            enable_multithread=False,
        )
        try:
            message = ws.recv()
            if isinstance(message, bytes):
                message = message[:100_000].decode("utf-8", errors="replace")
            else:
                message = str(message)[:100_000]
            try:
                parsed = json.loads(message)
                keys = list(parsed)[:80] if isinstance(parsed, dict) else []
                return {
                    "match_id": match_id,
                    "handshake": "connected",
                    "message_format": "json",
                    "top_level_keys": keys,
                    "contains_overs": "overs" in parsed if isinstance(parsed, dict) else False,
                    "contains_inns1": "inns1" in parsed if isinstance(parsed, dict) else False,
                    "contains_inns2": "inns2" in parsed if isinstance(parsed, dict) else False,
                    "contains_bat_now": "bat_now" in parsed if isinstance(parsed, dict) else False,
                    "contains_bowl_now": "bowl_now" in parsed if isinstance(parsed, dict) else False,
                    "first_message": redact(parsed),
                }
            except json.JSONDecodeError:
                return {"match_id": match_id, "handshake": "connected",
                        "message_format": "text", "first_message": message}
        except Exception as exc:
            return {"match_id": match_id, "handshake": "connected_no_message",
                    "receive_error": f"{type(exc).__name__}: {exc}"[:500]}
    except Exception as exc:
        return {"match_id": match_id, "handshake": "failed",
                "error_type": type(exc).__name__, "error": str(exc)[:1000]}
    finally:
        if ws is not None:
            try:
                ws.close()
            except Exception:
                pass


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="captures")
    parser.add_argument("--timeout", type=float, default=12.0)
    parser.add_argument("--websocket", action="store_true",
                        help="Connect to the supplied feed for the first live fixture; read one message only")
    args = parser.parse_args()
    if not 2 <= args.timeout <= 60:
        parser.error("--timeout must be between 2 and 60 seconds")

    session = requests.Session()
    session.headers.update({
        "Accept": "application/json, text/plain, */*",
        "Content-Type": "application/json",
        "Origin": ORIGIN,
        "Referer": ORIGIN + "/games",
        "User-Agent": "cricket-on-api-diagnostic/1.0",
    })

    probes = []
    for state in ("true", "false"):
        print(f"[+] POST fixture list: match_in_progress={state}, per_page=10")
        probes.append(post_fixtures(session, state, args.timeout))

    output: dict[str, Any] = {
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "two single-page fixture probes; no archive pagination or bulk collection",
        "endpoint": FIXTURE_URL,
        "fixture_probes": probes,
    }

    if args.websocket:
        live_payload = probes[0].get("response_json")
        candidates = sorted(find_fixture_arrays(live_payload), key=lambda x: x[0], reverse=True) if live_payload is not None else []
        match_id = None
        for _, _, records in candidates:
            for record in records:
                match_id = extract_match_id(record)
                if match_id:
                    break
            if match_id:
                break
        if match_id:
            print(f"[+] WebSocket probe for first live match ID: {match_id}")
            output["websocket_probe"] = probe_websocket(match_id, args.timeout)
        else:
            output["websocket_probe"] = {"skipped": "No match ID extracted from live fixture response"}

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = out / f"quantum-api-probe-{stamp}.json"
    path.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[+] Saved report: {path}")
    errors = [p for p in probes if "error" in p]
    print(f"[+] HTTP responses: {len(probes) - len(errors)}/2")
    if errors:
        print("[!] Request-level errors occurred; no HTTP status was received for those calls.")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
