from __future__ import annotations
import asyncio, json, os, re, time
from difflib import SequenceMatcher
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx
import websockets
from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from predictor import MultiFormatPredictor
from cricapi_provider import fetch_current_matches

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
WEB = ROOT / "web"
DEMO_MODE = os.getenv("DEMO_MODE", "0").strip().lower() in {"1", "true", "yes", "on"}
# This deployment is operated by the Intelligent Cricket site owner. Set this
# to NO only when connecting a dashboard that is not operated by the site owner.
IC_OWNER_MODE = os.getenv("IC_OWNER_MODE", "YES").strip().upper() == "YES"
WRITTEN_PERMISSION = os.getenv("IC_WRITTEN_PERMISSION", "NO").strip().upper() == "YES"
PERMISSION_REFERENCE = os.getenv("IC_PERMISSION_REFERENCE", "").strip()
FIXTURE_URL = (os.getenv("IC_FIXTURE_LIST_URL") or "https://www.intelligentcricket.com/api/db/getFixtureList").strip()
WS_TEMPLATE = (os.getenv("IC_WS_URL_TEMPLATE") or "wss://feed-widget.decimalcricket.net/isbd/{match_id}/intelligentcricket.com/external").strip()
ORIGIN = (os.getenv("IC_ORIGIN") or "https://www.intelligentcricket.com").strip()
MATCH_TYPES = tuple(dict.fromkeys(x.strip().upper() for x in os.getenv("IC_MATCH_TYPES", "QUANTUM").split(",") if x.strip())) or ("QUANTUM",)
PAGE_SIZE = max(1, min(100, int(os.getenv("IC_PAGE_SIZE", "20"))))
FIXTURE_REFRESH_SECONDS = max(10, int(os.getenv("IC_FIXTURE_POLL_SECONDS", "25")))
MAX_STREAMS = max(1, min(100, int(os.getenv("IC_MAX_WEBSOCKET_CONNECTIONS", "20"))))
MAX_FIXTURE_AGE_HOURS = max(1.0, min(24.0, float(os.getenv("IC_MAX_FIXTURE_AGE_HOURS", "4"))))
MAX_PAGES = max(1, min(50, int(os.getenv("IC_MAX_PAGES", "50"))))
MODEL_PATH = Path(os.getenv("MODEL_PATH", str(ROOT / "models" / "multiformat_models.joblib"))).expanduser()
if not MODEL_PATH.is_absolute():
    MODEL_PATH = ROOT / MODEL_PATH
MODEL_PATH = MODEL_PATH.resolve()
DATA_PROVIDER = os.getenv("DATA_PROVIDER", "intelligentcricket").strip().lower()
BUILD_VERSION = "2026-12-01-ball-by-ball-stream6"
CRICAPI_API_KEY = os.getenv("CRICAPI_API_KEY", "").strip()
# The published free live-score quota is 100 requests/day. 15-minute polling
# stays below that ceiling (96 scheduled calls/day) with a small restart buffer.
CRICAPI_REFRESH_SECONDS = max(900, int(os.getenv("CRICAPI_REFRESH_SECONDS", "900")))
def provider_configuration_blockers():
    """Return safe, non-secret reasons why the selected provider cannot start."""
    blockers = []
    if DEMO_MODE:
        blockers.append("DEMO_MODE is enabled; set DEMO_MODE=0")
        return blockers

    if DATA_PROVIDER == "cricapi":
        if not CRICAPI_API_KEY:
            blockers.append("CRICAPI_API_KEY is empty; obtain a CricketData API key and set it in live_dashboard/.env")
        return blockers

    if DATA_PROVIDER in {"intelligentcricket", "quantum"}:
        # Owner mode permits this site's dashboard to consume its own configured
        # fixture endpoint and score WebSocket without a separate permission ticket.
        if not IC_OWNER_MODE:
            if not WRITTEN_PERMISSION:
                blockers.append("IC_WRITTEN_PERMISSION is not YES")
            if not PERMISSION_REFERENCE:
                blockers.append("IC_PERMISSION_REFERENCE is empty")
        if not FIXTURE_URL.startswith("https://"):
            blockers.append("IC_FIXTURE_LIST_URL must use HTTPS")
        if not WS_TEMPLATE.startswith("wss://") or "{match_id}" not in WS_TEMPLATE:
            blockers.append("IC_WS_URL_TEMPLATE must use WSS and contain {match_id}")
        if not ORIGIN.startswith("https://"):
            blockers.append("IC_ORIGIN must use HTTPS")
        return blockers

    blockers.append("DATA_PROVIDER must be cricapi or intelligentcricket")
    return blockers

PROVIDER_BLOCKERS = tuple(provider_configuration_blockers())
PROVIDER_ENABLED = not PROVIDER_BLOCKERS
predictor = MultiFormatPredictor()

def preview_matches():
    now = time.time()
    samples = [
        ("preview-1", "Chennai (V)", "Gujarat (V)", 1, 12, 1, "0.4"),
        ("preview-2", "SL Legends (V)", "Eng Legends (V)", 5, 31, 2, "3.2"),
        ("preview-3", "Bengaluru (V)", "Mumbai (V)", 20, 109, 4, "13.5"),
    ]
    return [dict(id=mid, team1=a, team2=b, team_a=a, team_b=b, overs=o, format_overs=o,
                 score=f"{r}/{w}", runs=r, wickets=w, over=ov, overs_text=ov, innings="1",
                 target=None, last_ball="—", last_balls=[], status="PREVIEW",
                 prediction=None, win_a=None, win_b=None,
                 source="PREVIEW / NOT LIVE", updated_at=now)
            for mid,a,b,o,r,w,ov in samples]

def _num(value, default=None):
    if value is None: return default
    if isinstance(value, bool): return int(value)
    match = re.search(r"-?\d+", str(value).replace(",", ""))
    return int(match.group()) if match else default

def _score_pair(value):
    if value is None: return None, None
    match = re.search(r"(\d+)\s*(?:/|for)\s*(\d+)", str(value), re.I)
    return (int(match.group(1)), int(match.group(2))) if match else (None, None)

def _teams_from_name(match_name):
    source = re.sub(r"^\s*QUANTUM\s*:\s*", "", str(match_name or ""), flags=re.I).strip()
    venue = source.rsplit("from ", 1)[-1].strip() if "from " in source else "Venue not supplied"
    body = source.split(", from ", 1)[0]
    parts = re.split(r"\s+v\s+", body.split(",", 1)[0], maxsplit=1, flags=re.I)
    team1 = parts[0].strip() if parts else "Team 1"
    team2 = parts[1].strip() if len(parts) > 1 else "Team 2"
    competition = source.split(", ", 1)[1].split(", from ", 1)[0].strip() if ", " in source else "Quantum Cricket"
    return team1 or "Team 1", team2 or "Team 2", venue, competition

def detect_format(record, match_name=""):
    for key in ("overs_per_innings", "max_overs", "scheduled_overs", "format_overs"):
        val = _num(record.get(key))
        if val in (1, 5, 20): return val
    for key in ("teamone", "teamtwo"):
        team = record.get(key)
        if isinstance(team, dict):
            val = _num(team.get("maxOvers"))
            if val in (1, 5, 20): return val
    text = f"{match_name} {record.get('match_name','')} {record.get('competition','')}".casefold()
    if re.search(r"fast\s*5|five\s*over|5\s*over", text): return 5
    if re.search(r"turbo\s*classic|1\s*over|one\s*over", text): return 1
    if re.search(r"\b(t20|twenty\s*20|20\s*over|ipl|wpl|premier\s*league)\b", text): return 20
    return None

def normalize_fixture(raw):
    if not isinstance(raw, dict): return None
    mid = str(raw.get("match_id") or raw.get("id") or "").strip()
    if not mid: return None
    title = str(raw.get("match_name") or "Cricket match").strip()
    team1, team2, venue, competition = _teams_from_name(title)
    fmt = detect_format(raw, title)
    safe_id = quote(mid, safe="")
    return {"id":mid, "title":title, "team1":team1, "team2":team2,
            "team_a":team1, "team_b":team2,
            "fixture_team1":team1, "fixture_team2":team2,
            "venue":venue, "competition":competition,
            "scoreboard_url":f"https://www.intelligentcricket.com/games/scoreboard-demo?id={safe_id}&page=1",
            "widget_url":f"https://widget.decimalcricket.net/?id={safe_id}",
            "format_overs":fmt, "overs":fmt, "format_label":f"{fmt} OVER" if fmt else "FORMAT TBD",
            "status":str(raw.get("status") or "Match in Progress").strip(),
            "started_at":raw.get("match_start"), "updated_at":time.time(),
            "innings":"1", "runs":0, "wickets":0, "score":"0/0", "over":"0.0",
            "overs_text":"0.0", "score1":None, "score2":None, "target":None,
            "required_run_rate":None, "current_batting_team":None, "first_batting_team":None,
            "last_balls":[], "winner":None, "prediction":None, "source":"FIXTURE LIST",
            "feed_connected":False, "stream_connected":False, "last_event_at":None}

def is_current_live_fixture(fixture, now=None):
    if "match in progress" not in str(fixture.get("status") or "").casefold():
        return False
    raw = fixture.get("started_at")
    if not raw: return True
    try:
        started = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        if started.tzinfo is None: started = started.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return True
    now = now or datetime.now(timezone.utc)
    age = (now.astimezone(timezone.utc) - started.astimezone(timezone.utc)).total_seconds() / 3600
    # Probe response had old matches still labelled in-progress; filter stale starts.
    return -0.25 <= age <= MAX_FIXTURE_AGE_HOURS

def _scoreboard_pairs(items):
    pairs = {}
    if isinstance(items, list):
        for item in items:
            if isinstance(item, dict) and item.get("name") is not None:
                pairs[str(item["name"]).strip().casefold()] = item.get("value")
    elif isinstance(items, dict):
        pairs = {str(k).strip().casefold():v for k,v in items.items()}
    return pairs

def _ball_chip(item):
    result = str(item.get("result") or item.get("outcome_code") or item.get("event_code") or "").strip()
    ball = str(item.get("ball") or item.get("ball_id") or item.get("delivery_id") or "").strip()
    stamp = str(item.get("timestamp") or item.get("time") or "").strip()
    runs = _num(item.get("runs"), _num(item.get("total_runs"), 0)) or 0
    wicket_flag = item.get("is_wicket")
    if wicket_flag is None:
        wicket_flag = item.get("wicket")
    # Some scoregrid rows carry only ball + runs (or a wicket flag), without a label.
    if not result and wicket_flag:
        result = "wicket"
    elif not result and any(key in item for key in ("runs", "total_runs")):
        result = f"{runs} runs"
    # Ignore blank provider padding slots; they are not deliveries.
    if not result or result in {"---", "-", "NA", "N/A"} or not (ball or stamp):
        return None
    low = result.casefold()
    wicket_codes = {"ct", "bld", "lbw", "stm", "ro", "ro1", "hit wkt"}
    wicket = bool(wicket_flag) or "wicket" in low or low in wicket_codes or any(x in low for x in ("caught","bowled","stumped","run out"))
    if wicket: label, kind = "W", "wicket"
    elif "wide" in low or low in {"wd","wide","w"} or low.endswith("w"): label, kind = "WD", "extra"
    elif "no ball" in low or "noball" in low or low in {"nb","noball"} or re.fullmatch(r"\d*n", low): label, kind = "NB", "extra"
    elif runs == 0: label, kind = "•", "dot"
    else: label, kind = str(runs), "boundary" if runs >= 4 else "runs"
    return {"label":label, "kind":kind, "runs":runs, "result":result, "ball":ball, "timestamp":stamp}

def _team_key(value):
    return re.sub(r"[^a-z0-9]+", "", str(value or "").casefold())

_TEAM_NOISE = {"the", "v", "virtual", "legends", "women", "woman", "men", "mens", "womens", "team", "xi"}
_TEAM_TOKEN_ALIASES = {
    "aus": "australia",
    "eng": "england",
    "sa": "southafrica",
    "nz": "newzealand",
    "sl": "srilanka",
    "mi": "mumbai",
}

def _team_tokens(value):
    tokens = re.findall(r"[a-z0-9]+", str(value or "").casefold())
    return [_TEAM_TOKEN_ALIASES.get(token, token) for token in tokens if token not in _TEAM_NOISE]

def _team_match_score(left, right):
    left_key, right_key = _team_key(left), _team_key(right)
    if not left_key or not right_key:
        return 0.0
    if left_key == right_key:
        return 1.0
    left_tokens, right_tokens = _team_tokens(left), _team_tokens(right)
    if not left_tokens or not right_tokens:
        return 0.0
    if len(left_tokens) == 1 and len(left_tokens[0]) <= 5:
        if left_tokens[0] == "".join(token[0] for token in right_tokens):
            return 1.0
    if len(right_tokens) == 1 and len(right_tokens[0]) <= 5:
        if right_tokens[0] == "".join(token[0] for token in left_tokens):
            return 1.0
    overlap = len(set(left_tokens) & set(right_tokens))
    if overlap:
        return overlap / max(1, min(len(set(left_tokens)), len(set(right_tokens))))
    return SequenceMatcher(None, left_key, right_key).ratio()

def _team_slot(name, match):
    team1_names = (match.get("team1"), match.get("fixture_team1"), match.get("team_a"))
    team2_names = (match.get("team2"), match.get("fixture_team2"), match.get("team_b"))
    score1 = max((_team_match_score(name, candidate) for candidate in team1_names), default=0.0)
    score2 = max((_team_match_score(name, candidate) for candidate in team2_names), default=0.0)
    if score1 >= 0.55 and score1 > score2 + 0.05:
        return "team1"
    if score2 >= 0.55 and score2 > score1 + 0.05:
        return "team2"
    return None


def _format_over_ball(over, ball):
    """Format provider over/ball counters as cricket notation; ball six rolls over."""
    over_number = _num(over)
    ball_number = _num(ball)
    if over_number is None or ball_number is None or ball_number < 0:
        return None
    over_number += ball_number // 6
    ball_number = ball_number % 6
    return f"{over_number}.{ball_number}"


def _ball_identifier_over(value):
    """Parse IDs such as 4.40044 and 0.60006 into cricket over notation."""
    if value in (None, ""):
        return None
    match = re.match(r"^\s*(\d+)\.(\d+)", str(value))
    if not match:
        return None
    # Decimal Cricket IDs encode the delivery ordinal in the first digit after
    # the dot (e.g. 4.40044); a six represents the completed sixth ball.
    return _format_over_ball(match.group(1), match.group(2)[0])


def _over_ball_count(value):
    match = re.fullmatch(r"\s*(\d+)\.(\d)\s*", str(value or ""))
    if not match:
        return None
    return int(match.group(1)) * 6 + int(match.group(2))


def _display_over(value):
    """Render whole completed overs in cricket notation (5 -> 5.0)."""
    if value in (None, ""):
        return ""
    text = str(value).strip()
    if re.fullmatch(r"\d+", text):
        return f"{int(text)}.0"
    match = re.fullmatch(r"(\d+)\.(\d)", text)
    if match:
        return f"{int(match.group(1))}.{int(match.group(2))}"
    return text


def _scoregrid_over_text(scoregrid, innings):
    """Find the newest valid ball/over counter in this innings' scoregrid."""
    if not isinstance(scoregrid, dict):
        return None
    overs = scoregrid.get("overs")
    rows = overs.get(f"inns{innings}") if isinstance(overs, dict) else None
    candidates = []

    def add(value):
        parsed = _ball_identifier_over(value)
        if parsed is None and value not in (None, ""):
            text = str(value).strip()
            if re.fullmatch(r"\d+\.\d", text):
                parsed = text
        if parsed is not None:
            candidates.append(parsed)

    def inspect(node):
        if isinstance(node, dict):
            over_part = next((node.get(k) for k in ("over_number", "over_no", "over_num", "over") if node.get(k) not in (None, "")), None)
            ball_part = next((node.get(k) for k in ("ball_number", "ball_no", "delivery_number", "delivery_no", "ball_num") if node.get(k) not in (None, "")), None)
            if over_part is not None and ball_part is not None:
                combined = _format_over_ball(over_part, ball_part)
                if combined is not None:
                    candidates.append(combined)
            for key in ("ball", "ball_id", "delivery", "delivery_id", "last_ball", "next_ball"):
                if node.get(key) not in (None, ""):
                    add(node[key])
            for key in ("over_text", "overs_text", "current_over", "over_display", "overs"):
                if node.get(key) not in (None, ""):
                    add(node[key])
            for value in node.values():
                inspect(value)
        elif isinstance(node, list):
            for value in node:
                inspect(value)

    inspect(rows)
    for key in ("current_over", "over_text", "overs_text", "last_ball", "next_ball"):
        if scoregrid.get(key) not in (None, ""):
            add(scoregrid[key])
    if not candidates:
        return None
    return max(candidates, key=lambda value: _over_ball_count(value) or 0)

def _scoregrid_delivery_events(scoregrid, innings):
    """Extract per-ball rows from the provider's observed scoregrid innings array."""
    if not isinstance(scoregrid, dict):
        return []
    overs = scoregrid.get("overs")
    rows = overs.get(f"inns{innings}") if isinstance(overs, dict) else None
    found = []
    ball_keys = ("ball", "ball_id", "delivery", "delivery_id")
    run_keys = ("runs", "total_runs", "run", "runs_scored", "run_scored", "batsman_runs")
    result_keys = ("result", "outcome_code", "event_code", "outcome")

    def walk(node):
        if isinstance(node, dict):
            ball = next((node.get(k) for k in ball_keys if node.get(k) not in (None, "")), None)
            if ball is None:
                over_part = next((node.get(k) for k in ("over_number", "over_no", "over_num") if node.get(k) not in (None, "")), None)
                ball_part = next((node.get(k) for k in ("ball_number", "ball_no", "delivery_number", "delivery_no", "ball_num") if node.get(k) not in (None, "")), None)
                if over_part is not None and ball_part is not None:
                    ball = f"{over_part}.{ball_part}"
            raw_runs = next((node.get(k) for k in run_keys if node.get(k) not in (None, "")), None)
            result = next((node.get(k) for k in result_keys if node.get(k) not in (None, "")), None)
            if ball is not None and (raw_runs is not None or result is not None):
                runs = _num(raw_runs, _num(result, 0)) or 0
                item = {
                    "ball": str(ball),
                    "runs": runs,
                    "result": str(result or f"{runs} runs"),
                }
                stamp = node.get("timestamp") or node.get("time")
                if stamp:
                    item["timestamp"] = str(stamp)
                if node.get("is_wicket") is not None:
                    item["is_wicket"] = bool(node.get("is_wicket"))
                elif node.get("wicket") is not None:
                    item["wicket"] = bool(node.get("wicket"))
                found.append(item)
                return
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(rows)
    return found


def _scorecard_channel_event(payload, previous):
    """Convert the observed top-level scorecard channel into scoreboard pairs."""
    if not isinstance(payload, dict):
        return None, None

    innings = _num(payload.get("inns_now"), _num(previous.get("innings"), 1)) or 1
    innings = max(1, min(2, innings))
    current_row = payload.get(f"inns{innings}")
    if not isinstance(current_row, dict):
        return None, None

    runs = _num(current_row.get("runs"))
    wickets = _num(current_row.get("wkts"))
    if runs is None or wickets is None:
        return None, None

    current_team = str(payload.get("bat_now") or previous.get("current_batting_team") or "").strip()
    team_a = str(previous.get("team_a") or previous.get("team1") or "").strip()
    team_b = str(previous.get("team_b") or previous.get("team2") or "").strip()

    first = str(previous.get("first_batting_team") or "").strip()
    if not first and current_team:
        if innings == 1:
            first = current_team
        else:
            current_slot = _team_slot(current_team, previous)
            if current_slot == "team1":
                first = team_b
            elif current_slot == "team2":
                first = team_a

    second = ""
    if first:
        first_slot = _team_slot(first, previous)
        if first_slot == "team1":
            second = team_b
        elif first_slot == "team2":
            second = team_a

    previous_innings = _num(previous.get("innings"), 1) or 1
    over_map = previous.get("_scoregrid_over_by_innings")
    over_text = None
    if isinstance(over_map, dict):
        over_text = over_map.get(str(innings))
    if not over_text:
        over_text = _scoregrid_over_text(previous.get("_last_scoregrid"), innings)
    if not over_text:
        over_text = str(previous.get("over") or "0.0") if previous_innings == innings else "0.0"
    # Some scorecard revisions carry an explicit current-over field.
    for key in ("over_text", "overs_text", "current_over", "overs", "over"):
        candidate = current_row.get(key)
        if candidate not in (None, ""):
            match = re.search(r"\b(\d+\.\d+)\b", str(candidate))
            if match:
                over_text = match.group(1)
                break

    pairs = [
        {"name": "home", "value": team_a},
        {"name": "away", "value": team_b},
        {"name": "Current Batting Team", "value": current_team},
        {"name": "Current Innings", "value": str(innings)},
        {"name": "Current Innings Runs", "value": str(runs)},
        {"name": "Current Innings Wickets", "value": str(wickets)},
        {"name": "Current Innings Overs", "value": over_text},
        {"name": "Max Overs", "value": str(previous.get("format_overs") or "")},
    ]

    for idx in (1, 2):
        inning_row = payload.get(f"inns{idx}")
        if not isinstance(inning_row, dict):
            continue
        inning_runs = _num(inning_row.get("runs"))
        inning_wickets = _num(inning_row.get("wkts"))
        prior_row = previous.get(f"score{idx}") or {}
        inning_over = over_text if idx == innings else str(prior_row.get("overs") or "")
        if inning_runs is not None:
            pairs.append({"name": f"runs.{idx}", "value": str(inning_runs)})
        if inning_wickets is not None:
            pairs.append({"name": f"wkts.{idx}", "value": str(inning_wickets)})
        if inning_over:
            pairs.append({"name": f"overs.{idx}", "value": inning_over})
        batting_team = first if idx == 1 else second
        if batting_team:
            pairs.append({"name": f"batting.{idx}", "value": batting_team})

    description = str(payload.get("event_status") or "").strip()
    event = {
        "scoreline": f"{current_team} are {runs} for {wickets}, from {over_text} overs" if current_team else "",
        "scoreboard": pairs,
        "event_description": description,
    }
    innings_teams = {"1": first, "2": second}
    return event, innings_teams


def normalize_event(message, previous):
    if not isinstance(message, dict):
        return previous

    out = dict(previous)
    scoregrid_payload = message.get("scoregrid")
    if isinstance(scoregrid_payload, dict):
        grid_innings = _num(scoregrid_payload.get("inns_now"), _num(out.get("innings"), 1)) or 1
        grid_innings = max(1, min(2, grid_innings))
        out["_last_scoregrid"] = scoregrid_payload
        grid_over = _scoregrid_over_text(scoregrid_payload, grid_innings)
        if grid_over:
            over_map = dict(out.get("_scoregrid_over_by_innings") or {})
            over_map[str(grid_innings)] = grid_over
            out["_scoregrid_over_by_innings"] = over_map

    scorecard_payload = message.get("scorecard")
    scorecard_event = None
    if isinstance(scorecard_payload, dict):
        scorecard_event, innings_teams = _scorecard_channel_event(scorecard_payload, out)
        if innings_teams is not None:
            out["live_scorecard"] = {**scorecard_payload, "innings_teams": innings_teams}

    match_update = message.get("match_update")
    if isinstance(match_update, dict):
        caption = str(match_update.get("caption") or match_update.get("event_status") or "").strip()
        if caption:
            out["status"] = caption

    raw_event = message.get("event") if isinstance(message.get("event"), dict) else None
    event = raw_event or scorecard_event
    if raw_event and isinstance(scorecard_event, dict):
        # Keep the event's incremental ball list while filling missing totals
        # from the authoritative scorecard channel.
        merged_pairs = _scoreboard_pairs(scorecard_event.get("scoreboard"))
        merged_pairs.update(_scoreboard_pairs(raw_event.get("scoreboard")))
        event = {**scorecard_event, **raw_event}
        if merged_pairs:
            event["scoreboard"] = [{"name": key, "value": value} for key, value in merged_pairs.items()]
        if not raw_event.get("scoreline"):
            event["scoreline"] = scorecard_event.get("scoreline", "")
        if not raw_event.get("event_description"):
            event["event_description"] = scorecard_event.get("event_description", "")

    grid_innings = _num(scoregrid_payload.get("inns_now"), _num(out.get("innings"), 1)) or 1 if isinstance(scoregrid_payload, dict) else (_num(out.get("innings"), 1) or 1)
    grid_innings = max(1, min(2, grid_innings))
    grid_team = str((scoregrid_payload or {}).get("bat_now") or out.get("current_batting_team") or "").strip()
    grid_over = _scoregrid_over_text(scoregrid_payload, grid_innings) if isinstance(scoregrid_payload, dict) else None
    grid_events = _scoregrid_delivery_events(scoregrid_payload, grid_innings) if isinstance(scoregrid_payload, dict) else []

    if event is None and isinstance(scoregrid_payload, dict):
        scoreboard = [
            {"name": "Current Batting Team", "value": grid_team},
            {"name": "Current Innings", "value": str(grid_innings)},
        ]
        if grid_over:
            scoreboard.append({"name": "Current Innings Overs", "value": grid_over})
        if grid_events:
            event = {"scoreboard": scoreboard, "score": grid_events}
        elif grid_over:
            event = {"scoreboard": scoreboard}

    if event is None:
        event = message
    if not isinstance(event, dict):
        return previous

    event = dict(event)
    score_items = event.get("score") if isinstance(event.get("score"), list) else []
    if grid_events:
        score_items = list(score_items) + grid_events
        event["score"] = score_items

    pairs = _scoreboard_pairs(event.get("scoreboard"))
    if grid_over:
        raw_current_over = pairs.get("current innings overs")
        raw_part_over = pairs.get("current innings part overs")
        raw_over_text = str(raw_current_over).strip() if raw_current_over not in (None, "") else ""
        if not re.fullmatch(r"\d+\.\d", raw_over_text):
            # Provider scoreboard sometimes sends only whole overs ("2") while
            # scoregrid carries the current ball ("2.4"). Prefer scoregrid precision.
            pairs["current innings overs"] = grid_over
        else:
            existing_balls = _over_ball_count(raw_over_text)
            grid_balls = _over_ball_count(grid_over)
            if grid_balls is not None and (existing_balls is None or grid_balls >= existing_balls):
                pairs["current innings overs"] = grid_over
        if raw_part_over not in (None, "") and raw_current_over not in (None, ""):
            composed = _format_over_ball(raw_current_over, raw_part_over)
            current_value = pairs.get("current innings overs")
            composed_balls = _over_ball_count(composed) if composed else None
            current_balls = _over_ball_count(current_value) if current_value else None
            if composed_balls is not None and (current_balls is None or composed_balls > current_balls):
                pairs["current innings overs"] = composed
    if isinstance(scoregrid_payload, dict):
        pairs.setdefault("current innings", str(grid_innings))
        if grid_team:
            pairs.setdefault("current batting team", grid_team)

    home = str(pairs.get("home") or out.get("team1") or "").strip()
    away = str(pairs.get("away") or out.get("team2") or "").strip()
    if home:
        out["team1"] = out["team_a"] = home
    if away:
        out["team2"] = out["team_b"] = away

    innings = _num(pairs.get("current innings"), _num(out.get("innings"), 1)) or 1
    innings = max(1, min(2, innings))
    out["innings"] = str(innings)

    current = str(
        pairs.get("current batting team")
        or pairs.get(f"batting.{innings}")
        or ""
    ).strip()
    if current:
        out["current_batting_team"] = current
    current_team = str(current or out.get("current_batting_team") or "").strip()

    first = str(pairs.get("batting.1") or out.get("first_batting_team") or "").strip()
    if not first and innings == 1:
        first = current_team
    if first:
        out["first_batting_team"] = first

    scoreline = str(event.get("scoreline") or "").strip()
    scoreline_match = re.search(r"are\s+(\d+)\s+for\s+(\d+)", scoreline, re.I)
    if not scoreline_match:
        scoreline_match = re.search(r"(\d+)\s*/\s*(\d+)", scoreline)

    runs_value = pairs.get("current innings runs")
    wickets_value = pairs.get("current innings wickets")
    runs = _num(runs_value)
    wickets = _num(wickets_value)
    if runs is None and scoreline_match:
        runs = int(scoreline_match.group(1))
    if wickets is None and scoreline_match:
        wickets = int(scoreline_match.group(2))
    innings_runs_value = pairs.get(f"runs.{innings}")
    innings_wickets_value = pairs.get(f"wkts.{innings}")
    if runs is None:
        runs = _num(innings_runs_value)
    if wickets is None:
        wickets = _num(innings_wickets_value)

    previous_innings = _num(previous.get("innings"), innings) or innings
    innings_changed = previous_innings != innings

    # De-duplicate delivery IDs across the whole innings. Some provider packets
    # repeat the most recent balls; only genuinely new/corrected balls affect totals.
    incoming_chips = []
    for item in score_items:
        if isinstance(item, dict):
            chip = _ball_chip(item)
            if chip:
                incoming_chips.append(chip)
    seen_ball_events = dict(out.get("_seen_ball_events") or {})
    new_chips = []
    delta_runs = 0
    delta_wickets = 0
    for chip in incoming_chips:
        ball_id = chip.get("ball")
        stamp = chip.get("timestamp")
        key = f"{innings}|ball|{ball_id}" if ball_id else f"{innings}|time|{stamp}|{chip.get('result')}"
        current_value = {"runs": int(chip.get("runs") or 0), "wicket": int(chip.get("kind") == "wicket")}
        previous_value = seen_ball_events.get(key)
        if previous_value is None:
            delta_runs += current_value["runs"]
            delta_wickets += current_value["wicket"]
            new_chips.append(chip)
        else:
            old_runs = int(previous_value.get("runs") or 0)
            old_wicket = int(previous_value.get("wicket") or 0)
            delta_runs += current_value["runs"] - old_runs
            delta_wickets += current_value["wicket"] - old_wicket
            if previous_value != current_value:
                new_chips.append(chip)
        seen_ball_events[key] = current_value
    out["_seen_ball_events"] = seen_ball_events

    has_authoritative_totals = (
        runs_value not in (None, "") or scoreline_match is not None
        or innings_runs_value not in (None, "")
    )
    if not has_authoritative_totals:
        base_runs = 0 if innings_changed else int(out.get("runs") or 0)
        base_wickets = 0 if innings_changed else int(out.get("wickets") or 0)
        runs = base_runs + delta_runs
        wickets = base_wickets + delta_wickets
    else:
        runs = runs if runs is not None else int(out.get("runs") or 0)
        wickets = wickets if wickets is not None else int(out.get("wickets") or 0)
    if runs is None:
        runs = int(out.get("runs") or 0)
    if wickets is None:
        wickets = int(out.get("wickets") or 0)

    raw_over = pairs.get("current innings overs")
    raw_part = pairs.get("current innings part overs")
    innings_over = pairs.get(f"overs.{innings}")
    over_match = re.search(r"from\s+(\d+(?:\.\d+)?)\s+overs?", scoreline, re.I)
    over_text = over_match.group(1) if over_match else None

    # Prefer a complete decimal-over value (e.g. 0.2) before composing
    # integer overs + part overs. Some feed messages omit the part-overs field.
    if over_text is None:
        for candidate in (raw_over, innings_over):
            candidate_text = str(candidate).strip() if candidate not in (None, "") else ""
            decimal_match = re.search(r"\b(\d+\.\d+)\b", candidate_text)
            if decimal_match:
                over_text = decimal_match.group(1)
                break

    previous_over = str(out.get("over") or "0.0")
    if over_text is None and new_chips:
        for chip in reversed(new_chips):
            parsed_over = _ball_identifier_over(chip.get("ball"))
            if parsed_over is not None:
                over_text = parsed_over
                break
    if over_text is None and raw_over not in (None, "") and raw_part not in (None, ""):
        whole = _num(raw_over, 0) or 0
        part = _num(raw_part, 0) or 0
        over_text = f"{whole}.{part}"
    elif over_text is None and raw_over not in (None, ""):
        whole = _num(raw_over, 0) or 0
        try:
            previous_whole = int(previous_over.split(".", 1)[0])
        except (ValueError, AttributeError):
            previous_whole = -1
        # A heartbeat that only repeats the integer overs must not reset 0.4 to 0.0.
        over_text = previous_over if previous_whole == whole else f"{whole}.0"
    elif over_text is None and innings_over not in (None, ""):
        whole = _num(innings_over, 0) or 0
        try:
            previous_whole = int(previous_over.split(".", 1)[0])
        except (ValueError, AttributeError):
            previous_whole = -1
        over_text = previous_over if previous_whole == whole else f"{whole}.0"
    elif over_text is None:
        over_text = previous_over

    out.update({
        "runs": runs,
        "wickets": wickets,
        "score": f"{runs}/{wickets}",
        "over": over_text,
        "overs_text": over_text,
    })

    maximum = _num(pairs.get("max overs"))
    if maximum in (1, 5, 20):
        out["format_overs"] = out["overs"] = maximum
        out["format_label"] = f"{maximum} OVER"

    r1, r2 = _num(pairs.get("runs.1")), _num(pairs.get("runs.2"))
    w1, w2 = _num(pairs.get("wkts.1")), _num(pairs.get("wkts.2"))
    o1, o2 = pairs.get("overs.1"), pairs.get("overs.2")
    display_o1, display_o2 = _display_over(o1), _display_over(o2)
    if r1 is not None:
        out["score1"] = {"runs": r1, "wickets": w1 or 0, "overs": display_o1}
    if r2 is not None:
        out["score2"] = {"runs": r2, "wickets": w2 or 0, "overs": display_o2}

    # Scoreboard innings are numbered by batting order. Resolve team aliases
    # (e.g. AUS/Australia, WI/West Indies, RCB/Royal Challengers) to fixture sides.
    score_by_slot = {}
    for idx, score_row in ((1, out.get("score1")), (2, out.get("score2"))):
        batting_name = str(pairs.get(f"batting.{idx}") or "").strip()
        if not batting_name and idx == 1:
            batting_name = first
        if not batting_name and idx == 2 and first:
            first_slot = _team_slot(first, out)
            if first_slot:
                batting_name = out.get("team_b") if first_slot == "team1" else out.get("team_a")
        slot = _team_slot(batting_name, out) if batting_name else None
        if slot and isinstance(score_row, dict):
            score_by_slot[slot] = dict(score_row)

    current_slot = _team_slot(current_team, out) if current_team else None
    if current_slot:
        score_by_slot[current_slot] = {
            "runs": runs,
            "wickets": wickets,
            "overs": over_text,
        }
    elif first:
        first_slot = _team_slot(first, out)
        if first_slot:
            inferred_slot = first_slot if innings == 1 else ("team2" if first_slot == "team1" else "team1")
            current_slot = inferred_slot
            score_by_slot[inferred_slot] = {
                "runs": runs,
                "wickets": wickets,
                "overs": over_text,
            }

    out["current_batting_slot"] = current_slot
    out["team_scores"] = {
        "team1": score_by_slot.get("team1"),
        "team2": score_by_slot.get("team2"),
    }

    target = r1 + 1 if r1 is not None and innings == 2 else out.get("target")
    out["target"] = target
    if target is not None and out.get("format_overs"):
        try:
            completed, balls = (int(x) for x in over_text.split(".", 1))
            remaining = max(0, out["format_overs"] * 6 - (completed * 6 + balls))
            need = max(0, target - runs)
            out["required_run_rate"] = round(need / max(remaining / 6, 1 / 6), 2) if remaining else None
        except (ValueError, TypeError):
            out["required_run_rate"] = None

    description = str(event.get("event_description") or "").strip()
    winner = str(pairs.get("winner") or "").strip()
    if not winner:
        winner_match = re.search(r"Match Complete\s*[-:]\s*(.+?)\s+won\s+", description, re.I)
        if winner_match:
            winner = winner_match.group(1).strip()
    if winner:
        out["winner"] = winner
    if description:
        out["status"] = description

    history = [] if innings_changed else list(out.get("last_balls") or [])
    history.extend(new_chips)
    history.sort(key=lambda item: item.get("timestamp") or item.get("ball") or "")
    out["last_balls"] = history[-8:]
    out["last_ball"] = out["last_balls"][-1]["label"] if out["last_balls"] else "—"

    # Count every socket message separately from genuine score changes. Heartbeat
    # or metadata messages must not refresh the displayed live-score timestamp.
    now = time.time()
    out["event_count"] = int(out.get("event_count") or 0) + 1
    score_fields_present = any(
        pairs.get(key) not in (None, "")
        for key in (
            "current innings runs",
            "current innings wickets",
            "current innings overs",
            "current innings part overs",
            "runs.1",
            "wkts.1",
            "overs.1",
            "runs.2",
            "wkts.2",
            "overs.2",
            "current batting team",
            f"batting.{innings}",
        )
    )
    score_data_present = bool(scoreline_match or score_fields_present or new_chips)
    score1_state = out.get("score1") or {}
    score2_state = out.get("score2") or {}
    score_signature = (
        innings,
        runs,
        wickets,
        over_text,
        current_team,
        (score1_state.get("runs"), score1_state.get("wickets"), score1_state.get("overs")),
        (score2_state.get("runs"), score2_state.get("wickets"), score2_state.get("overs")),
        tuple((chip.get("timestamp"), chip.get("ball"), chip.get("result"), chip.get("runs")) for chip in history[-8:]),
    )
    if score_data_present:
        if score_signature != out.get("_score_signature"):
            out["score_update_count"] = int(out.get("score_update_count") or 0) + 1
            out["last_score_update_at"] = now
            out["last_event_at"] = now
        out["_score_signature"] = score_signature
        out["feed_connected"] = True

    out["stream_connected"] = True
    out["last_message_at"] = now
    out["source"] = "LIVE FEED" if out.get("feed_connected") else "WEBSOCKET"
    out["updated_at"] = now
    return out

class MatchHub:
    def __init__(self):
        self.matches = {}
        self.lock = asyncio.Lock()
        self.provider_status = "DISCONNECTED"
        self.provider_note = "Provider feed is not configured."
        self.last_sync = None
        self.stop = asyncio.Event()
        self.clients = set()

    async def snapshot(self):
        async with self.lock:
            rows = [dict(x) for x in self.matches.values()]
        rows.sort(key=lambda x:(x.get("format_overs") or 999,x.get("started_at") or "",x.get("id") or ""))
        return {"matches":rows,"provider_status":self.provider_status,
                "provider_note":self.provider_note,"last_sync":self.last_sync}

    async def broadcast(self):
        payload = await self.snapshot()
        stale = []
        for ws in list(self.clients):
            try: await ws.send_json(payload)
            except Exception: stale.append(ws)
        for ws in stale: self.clients.discard(ws)

    async def set_provider(self,status,note):
        self.provider_status=status; self.provider_note=note
        await self.broadcast()

    async def replace_fixtures(self, fixtures, update_dynamic=False):
        current = {}
        async with self.lock:
            for fresh in fixtures:
                mid = str(fresh.get("id") or "")
                if not mid:
                    continue
                previous = self.matches.get(mid, {})
                if update_dynamic:
                    # Polling APIs return refreshed scores; new state must win.
                    merged = {**previous, **fresh}
                else:
                    # Quantum fixture discovery is metadata-only; preserve WebSocket scores.
                    merged = {**fresh, **previous}
                    for field in ("title","team1","team2","team_a","team_b","fixture_team1","fixture_team2","venue","competition",
                                  "scoreboard_url","widget_url","format_overs","overs","format_label","started_at","status"):
                        if fresh.get(field) not in (None,""):
                            merged[field] = fresh[field]
                current[mid] = merged
            self.matches = current
            self.last_sync = time.time()
        await self.broadcast()

    async def upsert(self,match):
        mid = str(match.get("id") or "")
        if not mid: return
        async with self.lock:
            self.matches[mid] = match; self.last_sync = time.time()
        await self.broadcast()

hub = MatchHub()

async def fetch_live_fixtures(client):
    found = {}
    for match_type in MATCH_TYPES:
        page = 1
        while page <= MAX_PAGES:
            body = {"match_type":match_type,"match_in_progress":"true","page":page,"per_page":PAGE_SIZE}
            response = await client.post(FIXTURE_URL,json=body,
                headers={"Origin":ORIGIN,"Referer":ORIGIN.rstrip("/")+"/games"})
            response.raise_for_status()
            payload = response.json()
            data = payload.get("data",{}) if isinstance(payload,dict) else {}
            batch = data.get("matches",[]) if isinstance(data,dict) else []
            if not isinstance(batch,list) or not batch: break
            for raw in batch:
                fixture = normalize_fixture(raw)
                if fixture and is_current_live_fixture(fixture): found[fixture["id"]] = fixture
            totals = data.get("totals",{}) if isinstance(data,dict) else {}
            last_page = _num(totals.get("total_pages"),page) or page
            if page >= last_page: break
            page += 1
            await asyncio.sleep(0.35)
    return list(found.values())

async def stream_match(fixture, completed_ids):
    mid = str(fixture["id"])
    url = WS_TEMPLATE.replace("{match_id}",quote(mid,safe=""))
    state = dict(fixture); delay = 1.5
    while not hub.stop.is_set():
        try:
            async with websockets.connect(url,origin=ORIGIN,ping_interval=20,ping_timeout=20,
                                          open_timeout=12,max_size=2*1024*1024) as socket:
                delay = 1.5
                state["stream_connected"] = True
                state["stream_connected_at"] = time.time()
                await hub.upsert(state)
                await hub.set_provider(
                    "STREAM_CONNECTED",
                    f"Live WebSocket handshake succeeded for match {mid}; waiting for the first score event."
                )
                async for raw in socket:
                    try: message = json.loads(raw)
                    except (json.JSONDecodeError,TypeError): continue
                    if not isinstance(message,dict): continue
                    state = normalize_event(message,state)
                    prediction = predictor.predict(state)
                    if state.get("feed_connected"):
                        await hub.set_provider(
                            "STREAMING",
                            f"Score data received from Intelligent Cricket for match {mid}; "
                            f"{state.get('score_update_count', 0)} distinct score updates observed."
                        )
                    else:
                        await hub.set_provider(
                            "STREAM_CONNECTED",
                            f"WebSocket connected for match {mid}; waiting for the first score payload."
                        )
                    state["prediction"] = prediction
                    state["win_a"] = prediction.get("win_a") if prediction and prediction.get("available") else None
                    state["win_b"] = prediction.get("win_b") if prediction and prediction.get("available") else None
                    await hub.upsert(state)
                    if "match complete" in str(state.get("status","")).casefold():
                        completed_ids.add(mid); return
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            state["stream_connected"] = False
            state["stream_disconnected_at"] = time.time()
            await hub.upsert(state)
            await hub.set_provider("RECONNECTING",f"Match {mid} stream disconnected ({type(exc).__name__}); reconnecting.")
            await asyncio.sleep(delay)
            delay = min(delay*1.8,30)
        else:
            # A clean upstream close is still a disconnect: reconnect instead of
            # leaving this match without updates until the next fixture poll.
            if not hub.stop.is_set():
                state["stream_connected"] = False
                state["stream_disconnected_at"] = time.time()
                await hub.upsert(state)
                await hub.set_provider("RECONNECTING",f"Match {mid} stream closed normally; reconnecting.")
                await asyncio.sleep(delay)
                delay = min(delay*1.8,30)

async def provider_loop():
    completed_ids = set()
    tasks = {}
    async with httpx.AsyncClient(timeout=15) as client:
        while not hub.stop.is_set():
            try:
                fixtures = await fetch_live_fixtures(client)
                raw_ids = {x["id"] for x in fixtures}
                completed_ids.intersection_update(raw_ids)
                fixtures = [x for x in fixtures if x["id"] not in completed_ids]
                await hub.replace_fixtures(fixtures)
                live_ids = {x["id"] for x in fixtures}
                for mid in list(tasks):
                    task = tasks[mid]
                    if mid not in live_ids or task.done():
                        if not task.done(): task.cancel()
                        tasks.pop(mid,None)
                for fixture in fixtures:
                    mid = fixture["id"]
                    if mid not in tasks and len(tasks) < MAX_STREAMS:
                        tasks[mid] = asyncio.create_task(stream_match(fixture,completed_ids),name=f"feed-{mid}")
                active = sum(not t.done() for t in tasks.values())
                waiting = max(0,len(fixtures)-active)
                if not fixtures:
                    await hub.set_provider(
                        "NO_LIVE_FIXTURES",
                        "The approved fixture endpoint returned no current live Quantum matches."
                    )
                else:
                    await hub.set_provider(
                        "FIXTURES_OK",
                        f"Fixture API returned {len(fixtures)} current matches; "
                        f"{active} WebSocket streams active; {waiting} waiting for an approved stream slot. "
                        "This is not marked LIVE until a score event arrives."
                    )
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                await hub.set_provider("ERROR",f"Live fixture refresh failed: {type(exc).__name__}. Check Intelligent Cricket connector settings.")
            try: await asyncio.wait_for(hub.stop.wait(),timeout=FIXTURE_REFRESH_SECONDS)
            except asyncio.TimeoutError: pass

async def cricapi_provider_loop():
    """Poll the public CricAPI currentMatches endpoint within its free quota."""
    async with httpx.AsyncClient(timeout=25) as client:
        while not hub.stop.is_set():
            try:
                matches, info = await fetch_current_matches(client, CRICAPI_API_KEY)
                await hub.replace_fixtures(matches, update_dynamic=True)
                scored = sum(1 for match in matches if match.get("feed_connected"))
                hits_today = info.get("hitsToday")
                hits_limit = info.get("hitsLimit")
                usage = f" API usage: {hits_today}/{hits_limit} daily calls." if hits_today is not None and hits_limit is not None else ""
                if matches:
                    note = (
                        f"CricAPI returned {len(matches)} current real-world matches; "
                        f"{scored} include score rows. Poll interval: {CRICAPI_REFRESH_SECONDS // 60} minutes. "
                        "This provider does not supply Intelligent Cricket QUANTUM virtual fixtures "
                        "or delivery-by-delivery events." + usage
                    )
                    await hub.set_provider("POLLING", note)
                else:
                    await hub.set_provider(
                        "NO_LIVE_FIXTURES",
                        "CricAPI request succeeded, but its currentMatches endpoint returned no matches." + usage
                    )
            except asyncio.CancelledError:
                raise
            except httpx.HTTPStatusError as exc:
                code = exc.response.status_code
                if code in (401, 403):
                    await hub.set_provider(
                        "AUTH_REQUIRED",
                        f"CricAPI returned HTTP {code}. Try its public keyless access or add your own CRICAPI_API_KEY to live_dashboard/.env."
                    )
                elif code == 429:
                    await hub.set_provider("RATE_LIMITED", "CricAPI rate limit reached. Polling is paused until the next configured interval.")
                else:
                    await hub.set_provider("ERROR", f"CricAPI request failed with HTTP {code}.")
            except Exception as exc:
                # Do not expose request URLs or query parameters: they may contain an API key.
                await hub.set_provider("ERROR", f"CricAPI connection failed: {type(exc).__name__}. Check network access and provider availability.")
            try:
                await asyncio.wait_for(hub.stop.wait(), timeout=CRICAPI_REFRESH_SECONDS)
            except asyncio.TimeoutError:
                pass




@asynccontextmanager
async def lifespan(app):
    task = None
    if DEMO_MODE:
        async with hub.lock:
            for row in preview_matches(): hub.matches[row["id"]] = row
        await hub.set_provider("PREVIEW","Synthetic preview cards only. No real feed is connected.")
    elif PROVIDER_ENABLED:
        if DATA_PROVIDER == "cricapi":
            await hub.set_provider(
                "CONNECTING",
                "Starting CricAPI public current-match feed. Keyless mode may be delayed; polling is quota-limited."
            )
            task = asyncio.create_task(cricapi_provider_loop(), name="cricapi-live-provider")
        else:
            await hub.set_provider("CONNECTING","Owner mode enabled; starting the Intelligent Cricket QUANTUM fixture and score feed.")
            task = asyncio.create_task(provider_loop(),name="approved-live-cricket-provider")
    else:
        await hub.set_provider(
            "DISCONNECTED",
            "No live requests made. Configuration blockers: " + "; ".join(PROVIDER_BLOCKERS)
        )
    yield
    hub.stop.set()
    if task:
        task.cancel()
        try: await task
        except asyncio.CancelledError: pass

app = FastAPI(title="Quantum Cricket Live Center",version="2.0",lifespan=lifespan)
app.mount("/assets",StaticFiles(directory=WEB),name="assets")

@app.get("/")
async def index():
    return FileResponse(WEB/"index.html")

@app.get("/api/health")
async def health():
    return {"ok":True,"mode":"PREVIEW" if DEMO_MODE else ("LIVE CONNECTOR READY" if PROVIDER_ENABLED else "LIVE DISABLED"),
            "demo_mode":DEMO_MODE,
            "data_provider":DATA_PROVIDER,
            "provider_enabled":PROVIDER_ENABLED,
            "owner_mode":IC_OWNER_MODE,
            "provider_blockers":list(PROVIDER_BLOCKERS),
            "provider_status":hub.provider_status,
            "provider_note":hub.provider_note,
            "poll_interval_seconds":CRICAPI_REFRESH_SECONDS if DATA_PROVIDER == "cricapi" else FIXTURE_REFRESH_SECONDS,
            "cricapi_key_configured":bool(CRICAPI_API_KEY),
            "build_version":BUILD_VERSION,
            "model_loaded":predictor.loaded,"model_path_exists":predictor.path.is_file(),
            "model_slots":predictor.available_slots(),
            "model_error":(predictor.load_error.split(":",1)[0] if predictor.load_error else None),
            "matches":len((await hub.snapshot())["matches"])}

@app.get("/api/matches")
async def matches(format: str = "all"):
    rows = (await hub.snapshot())["matches"]
    if format in ("1","5","20"): rows = [m for m in rows if str(m.get("format_overs")) == format]
    return {"matches":rows,"total":len(rows)}

@app.get("/api/state")
async def state():
    return await hub.snapshot()

@app.websocket("/ws")
async def ws_endpoint(socket: WebSocket):
    await socket.accept(); hub.clients.add(socket)
    try:
        await socket.send_json(await hub.snapshot())
        while True: await socket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        hub.clients.discard(socket)
