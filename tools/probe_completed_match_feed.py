#!/usr/bin/env python3
"""One-match diagnostic: test whether the supplied live WebSocket serves a completed ID.

Connects to exactly one caller-supplied match ID and reads at most three messages
within a bounded time. It does not iterate fixture IDs or bulk-download history.
"""
from __future__ import annotations

import argparse
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import websocket

ORIGIN = "https://www.intelligentcricket.com"
WS_TEMPLATE = "wss://feed-widget.decimalcricket.net/isbd/{match_id}/intelligentcricket.com/external"
SECRET_KEY = re.compile(r"(authorization|token|secret|password|cookie|session|credential)", re.I)


def redact(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): "[REDACTED]" if SECRET_KEY.search(str(k)) else redact(v)
                for k, v in obj.items()}
    if isinstance(obj, list):
        return [redact(x) for x in obj]
    return obj


def summarize_message(raw: str, index: int) -> dict[str, Any]:
    try:
        value = json.loads(raw)
    except json.JSONDecodeError:
        return {"index": index, "format": "text", "preview": raw[:1000]}
    event = value.get("event", {}) if isinstance(value, dict) else {}
    score = event.get("score") if isinstance(event, dict) else None
    scoreboard = event.get("scoreboard") if isinstance(event, dict) else None
    return {
        "index": index,
        "format": "json",
        "top_level_keys": list(value)[:80] if isinstance(value, dict) else [],
        "state": value.get("state") if isinstance(value, dict) else None,
        "msg_type": value.get("msg_type") if isinstance(value, dict) else None,
        "event_description": event.get("event_description") if isinstance(event, dict) else None,
        "match_id": event.get("match_id") if isinstance(event, dict) else None,
        "scoreline": event.get("scoreline") if isinstance(event, dict) else None,
        "score_event_count": len(score) if isinstance(score, list) else None,
        "scoreboard_item_count": len(scoreboard) if isinstance(scoreboard, list) else None,
        "event_keys": list(event)[:80] if isinstance(event, dict) else [],
        "sample_score_events": redact(score[:100]) if isinstance(score, list) else None,
        "sample_scoreboard": redact(scoreboard[:100]) if isinstance(scoreboard, list) else None,
        "top_level_overs_present": "overs" in value if isinstance(value, dict) else False,
        "top_level_inns1_present": "inns1" in value if isinstance(value, dict) else False,
        "top_level_inns2_present": "inns2" in value if isinstance(value, dict) else False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--match-id", required=True)
    parser.add_argument("--timeout", type=float, default=8.0)
    parser.add_argument("--max-messages", type=int, default=3)
    parser.add_argument("--out", default="captures")
    args = parser.parse_args()

    if not re.fullmatch(r"[A-Za-z0-9_-]{4,80}", args.match_id):
        parser.error("Invalid match ID format")
    if not 2 <= args.timeout <= 15:
        parser.error("--timeout must be between 2 and 15 seconds")
    if not 1 <= args.max_messages <= 3:
        parser.error("--max-messages must be between 1 and 3")

    url = WS_TEMPLATE.format(match_id=args.match_id)
    ws = None
    result: dict[str, Any] = {
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "match_id": args.match_id,
        "source": "user-supplied live WebSocket route",
        "scope": f"one match only; max_messages={args.max_messages}",
        "messages": [],
    }
    try:
        ws = websocket.create_connection(
            url, timeout=args.timeout, origin=ORIGIN, enable_multithread=False
        )
        result["handshake"] = "connected"
        started = time.monotonic()
        for i in range(1, args.max_messages + 1):
            try:
                item = ws.recv()
                if isinstance(item, bytes):
                    item = item.decode("utf-8", errors="replace")
                result["messages"].append(summarize_message(str(item)[:200_000], i))
            except websocket.WebSocketTimeoutException:
                result["receive_timeout"] = True
                break
            except Exception as exc:
                result["receive_error"] = f"{type(exc).__name__}: {exc}"[:500]
                break
            if time.monotonic() - started >= args.timeout:
                break
    except Exception as exc:
        result["handshake"] = "failed"
        result["error"] = f"{type(exc).__name__}: {exc}"[:1000]
    finally:
        if ws is not None:
            try:
                ws.close()
            except Exception:
                pass

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = out / f"completed-match-feed-probe-{args.match_id}-{stamp}.json"
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"[+] Match ID: {args.match_id}")
    print(f"[+] WebSocket: {result.get('handshake')}")
    print(f"[+] Messages received: {len(result['messages'])}")
    for message in result["messages"]:
        print(f"[+] Message {message['index']}: {message.get('format')} | "
              f"score events={message.get('score_event_count')} | "
              f"scoreboard items={message.get('scoreboard_item_count')} | "
              f"scoreline={message.get('scoreline')}")
    if result.get("error"):
        print(f"[!] {result['error']}")
    print(f"[+] Saved diagnostic summary: {path}")
    return 0 if result.get("handshake") == "connected" else 2


if __name__ == "__main__":
    raise SystemExit(main())
