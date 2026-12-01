"""CricAPI public current-match adapter.

This source is a fallback for ordinary real-world cricket only. It does not
provide Intelligent Cricket / QUANTUM virtual fixtures or per-ball events.
"""
from __future__ import annotations

import re
import time
from typing import Any

import httpx

CRICAPI_CURRENT_MATCHES_URL = "https://api.cricapi.com/v1/currentMatches"


class CricApiProviderError(RuntimeError):
    """Provider error with messages safe to expose in the dashboard."""


def _as_int(value: Any, default: int = 0) -> int:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def _team_from_innings(label: Any) -> str | None:
    text = str(label or "").strip()
    match = re.match(r"(.+?)\s+Inning\s+\d+\s*$", text, re.IGNORECASE)
    return match.group(1).strip() if match else None


def normalize_current_match(raw: dict[str, Any], fetched_at: float | None = None) -> dict[str, Any] | None:
    """Map CricAPI currentMatches records into the dashboard's match schema."""
    if not isinstance(raw, dict):
        return None

    match_id = str(raw.get("id") or "").strip()
    if not match_id:
        return None

    teams = raw.get("teams") if isinstance(raw.get("teams"), list) else []
    team_info = raw.get("teamInfo") if isinstance(raw.get("teamInfo"), list) else []
    names = [str(name).strip() for name in teams if str(name).strip()]
    if len(names) < 2:
        names = [
            str(item.get("name") or "").strip()
            for item in team_info
            if isinstance(item, dict) and str(item.get("name") or "").strip()
        ]
    team_a = names[0] if names else "Team 1"
    team_b = names[1] if len(names) > 1 else "Team 2"

    match_type = str(raw.get("matchType") or "CRICKET").strip().upper()
    if match_type == "T20":
        format_overs, format_label = 20, "T20"
    elif match_type == "ODI":
        format_overs, format_label = 50, "ODI"
    elif match_type == "TEST":
        format_overs, format_label = None, "TEST"
    else:
        format_overs, format_label = None, match_type

    score_rows = raw.get("score") if isinstance(raw.get("score"), list) else []
    parsed_scores: list[dict[str, Any]] = []
    for row in score_rows:
        if not isinstance(row, dict):
            continue
        parsed_scores.append({
            "runs": _as_int(row.get("r")),
            "wickets": _as_int(row.get("w")),
            "overs": str(row.get("o") if row.get("o") is not None else ""),
            "innings_label": str(row.get("inning") or ""),
            "team": _team_from_innings(row.get("inning")),
        })

    current = parsed_scores[-1] if parsed_scores else {}
    first = parsed_scores[0] if parsed_scores else {}
    current_innings = len(parsed_scores) if parsed_scores else 1
    batting_team = current.get("team")
    first_batting_team = first.get("team")

    runs = current.get("runs", 0)
    wickets = current.get("wickets", 0)
    over_text = current.get("overs") or "0.0"
    try:
        over_display = f"{float(over_text):g}"
    except (TypeError, ValueError):
        over_display = str(over_text)

    first_score = parsed_scores[0] if parsed_scores else None
    second_score = parsed_scores[1] if len(parsed_scores) > 1 else None
    target = first_score["runs"] + 1 if second_score else None

    status = str(raw.get("status") or "Current match").strip()
    title = str(raw.get("name") or f"{team_a} vs {team_b}").strip()
    return {
        "id": match_id,
        "title": title,
        "team1": team_a,
        "team2": team_b,
        "team_a": team_a,
        "team_b": team_b,
        "venue": str(raw.get("venue") or ""),
        "competition": str(raw.get("series") or ""),
        "format_overs": format_overs,
        "overs": format_overs if format_overs is not None else 0,
        "format_label": format_label,
        "match_type": match_type,
        "status": status,
        "started_at": raw.get("dateTimeGMT") or raw.get("date"),
        "updated_at": fetched_at if fetched_at is not None else time.time(),
        "innings": str(min(max(current_innings, 1), 4)),
        "runs": runs,
        "wickets": wickets,
        "score": f"{runs}/{wickets}" if parsed_scores else "—",
        "over": over_display,
        "overs_text": over_display,
        "score1": first_score,
        "score2": second_score,
        "target": target,
        "required_run_rate": None,
        "current_batting_team": batting_team,
        "first_batting_team": first_batting_team,
        "last_ball": "—",
        "last_balls": [],
        "winner": raw.get("matchWinner"),
        "prediction": None,
        "win_a": None,
        "win_b": None,
        "source": "CRICAPI · PUBLIC LIVE SCORES",
        "feed_connected": bool(parsed_scores),
        "provider_source": "CricAPI",
    }


async def fetch_current_matches(
    client: httpx.AsyncClient,
    api_key: str = "",
    offset: int = 0,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Fetch current matches using a registered CricketData API key."""
    if not api_key.strip():
        raise CricApiProviderError(
            "A registered CricketData API key is required. Add CRICAPI_API_KEY to live_dashboard/.env."
        )
    params: dict[str, Any] = {
        "apikey": api_key.strip(),
        "offset": max(0, int(offset)),
    }

    response = await client.get(
        CRICAPI_CURRENT_MATCHES_URL,
        params=params,
        headers={"Accept": "application/json"},
    )
    response.raise_for_status()

    try:
        payload = response.json()
    except ValueError as exc:
        raise CricApiProviderError("CricAPI returned a non-JSON response.") from exc

    if not isinstance(payload, dict):
        raise CricApiProviderError("CricAPI returned an unexpected response shape.")

    status = str(payload.get("status") or "").lower()
    if status != "success":
        reason = payload.get("message") or payload.get("reason") or payload.get("info") or "request rejected"
        reason_text = str(reason)
        if "api key" in reason_text.lower() or "apikey" in reason_text.lower():
            raise CricApiProviderError("CricAPI requires a valid key for this request. Add CRICAPI_API_KEY to live_dashboard/.env.")
        raise CricApiProviderError(f"CricAPI rejected the request: {reason_text[:180]}")

    rows = payload.get("data")
    if not isinstance(rows, list):
        raise CricApiProviderError("CricAPI response did not contain a match list.")

    fetched_at = time.time()
    matches = [
        item for item in (normalize_current_match(row, fetched_at) for row in rows)
        if item is not None
    ]
    info = payload.get("info") if isinstance(payload.get("info"), dict) else {}
    return matches, info
