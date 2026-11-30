from __future__ import annotations
import asyncio, json, os, re, time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
import httpx
import websockets
from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from predictor import MultiFormatPredictor

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
WEB = ROOT / "web"
DEMO = os.getenv("DEMO_MODE", "1") == "1"
PERMISSION_OK = (os.getenv("PROVIDER_WRITTEN_PERMISSION") == "YES" and bool(os.getenv("PROVIDER_PERMISSION_REFERENCE")))
FIXTURE_URL = os.getenv("PROVIDER_FIXTURE_LIST_URL", "").strip()
WS_TEMPLATE = os.getenv("PROVIDER_WS_URL_TEMPLATE", "").strip()
MAX_STREAMS = max(1, min(50, int(os.getenv("MAX_MATCH_STREAMS", "20"))))
predictor = MultiFormatPredictor()

def preview_matches() -> list[dict[str, Any]]:
    examples = [
        ("preview-1", "Nexus Strikers", "Orbit Kings", 1, "12/2", "0.4", "LIVE", 53, 47),
        ("preview-2", "Mumbai Meteors", "Pune Panthers", 5, "34/1", "3.2", "LIVE", 61, 39),
        ("preview-3", "Delhi Dynamos", "Chennai Chargers", 20, "118/4", "14.2", "LIVE", 56, 44),
        ("preview-4", "Coastal XI", "Highland CC", 20, "166/7", "20.0", "INNINGS BREAK", 50, 50),
    ]
    return [dict(id=i, team_a=a, team_b=b, overs=o, score=s, over=ov, status=st,
                 win_a=pa, win_b=pb, target=None, last_ball="—", updated_at=time.time(),
                 source="PREVIEW / NOT LIVE") for i,a,b,o,s,ov,st,pa,pb in examples]

class MatchHub:
    def __init__(self) -> None:
        self.matches = {x["id"]: x for x in preview_matches()}
        self.lock = asyncio.Lock()
        self.tasks: dict[str, asyncio.Task] = {}
        self.stop = asyncio.Event()

    async def snapshot(self):
        async with self.lock:
            return sorted((dict(x) for x in self.matches.values()),
                          key=lambda x: (x.get("status") != "LIVE", x.get("overs", 99), x.get("team_a", "")))

    async def replace_fixtures(self, fixtures):
        async with self.lock:
            for raw in fixtures:
                item = normalize_fixture(raw)
                if item:
                    old = self.matches.get(item["id"], {})
                    self.matches[item["id"]] = {**old, **item}

    async def update_event(self, match_id, event):
        async with self.lock:
            old = self.matches.get(match_id, {"id": match_id, "last_balls": []})
            normalized = normalize_event(event)
            old.update({k:v for k,v in normalized.items() if v is not None})
            ball = normalized.get("ball_event")
            if ball:
                history = list(old.get("last_balls") or [])
                if not history or history[-1].get("event_id") != ball.get("event_id"):
                    history.append(ball)
                old["last_balls"] = history[-6:]
            old["updated_at"] = time.time()
            old["source"] = "LIVE FEED"
            prediction = predictor.predict(old)
            if prediction and prediction.get("available"):
                old["win_a"], old["win_b"] = prediction["win_a"], prediction["win_b"]
                old["prediction"] = prediction
            elif normalized.get("win_a") is None or normalized.get("win_b") is None:
                old["win_a"], old["win_b"] = None, None
                old["prediction"] = prediction
            self.matches[match_id] = old

def first(d, keys, default=None):
    for key in keys:
        if d.get(key) is not None:
            return d[key]
    return default

def parse_score(value):
    if value is None:
        return None, None
    match = re.search(r"(\d+)\s*/\s*(\d+)", str(value))
    return (int(match.group(1)), int(match.group(2))) if match else (None, None)

def normalize_fixture(raw):
    if not isinstance(raw, dict):
        return None
    mid = str(first(raw, ("match_id", "id", "fixture_id", "game_id"), "")).strip()
    if not mid:
        return None
    fmt = first(raw, ("format", "overs", "over_format", "match_overs"), 20)
    m = re.search(r"\d+", str(fmt))
    overs = int(m.group()) if m else 20
    teams = raw.get("teams") if isinstance(raw.get("teams"), dict) else {}
    team_a = str(first(raw, ("team_a", "home_team", "team1", "team_1"), teams.get("a", "Team A")))
    team_b = str(first(raw, ("team_b", "away_team", "team2", "team_2"), teams.get("b", "Team B")))
    score = str(first(raw, ("score", "scoreline"), "0/0"))
    runs, wickets = parse_score(score)
    over = str(first(raw, ("over", "overs_completed", "current_over"), "0.0"))
    target = first(raw, ("target", "target_score"))
    return {"id":mid, "team_a":team_a, "team_b":team_b, "team1":team_a, "team2":team_b,
            "overs":overs, "format_overs":overs, "status":str(first(raw, ("status","state","match_status"), "LIVE")).upper(),
            "score":score, "runs":runs or 0, "wickets":wickets or 0, "over":over, "overs_text":over,
            "innings":str(first(raw, ("innings","innings_number"), "2" if target else "1")),
            "first_batting_team":first(raw, ("first_batting_team","team_batted_first")),
            "current_batting_team":first(raw, ("current_batting_team","batting_team")),
            "target":target, "last_ball":str(first(raw, ("last_ball","last_delivery","recent_ball"), "—")),
            "last_balls":[], "source":"LIVE FEED", "updated_at":time.time()}

def normalize_event(event):
    if not isinstance(event, dict):
        return {}
    values = {}
    board = event.get("scoreboard")
    if isinstance(board, list):
        for pair in board:
            if isinstance(pair, dict) and pair.get("name") is not None:
                values[str(pair["name"]).lower()] = pair.get("value")
    score = first(event, ("score","scoreline","display_score"), values.get("scoreline"))
    runs = first(event, ("runs","total_runs"), values.get("runs"))
    wickets = first(event, ("wickets","wickets_lost"), values.get("wickets"))
    parsed_runs, parsed_wickets = parse_score(score)
    if runs is None: runs = parsed_runs
    if wickets is None: wickets = parsed_wickets
    if score is None and runs is not None: score = str(runs) + "/" + str(wickets or 0)
    over = first(event, ("over","overs","overs_completed"), values.get("overs", values.get("over")))
    target = first(event, ("target","target_score"), values.get("target"))
    innings = first(event, ("innings","innings_number"), "2" if target else None)
    ball_payload = event.get("delivery") or event.get("last_ball_event")
    if not isinstance(ball_payload, dict) and first(event, ("last_ball_runs","ball_runs","delivery_runs")) is not None:
        ball_payload = {"runs":first(event, ("last_ball_runs","ball_runs","delivery_runs")),
                        "is_wicket":bool(first(event, ("last_ball_is_wicket","is_wicket"), False)),
                        "is_extra":bool(first(event, ("last_ball_is_extra","is_extra"), False)),
                        "event_id":first(event, ("event_id","ball_id","delivery_id"))}
    ball_event = None
    if isinstance(ball_payload, dict) and ball_payload.get("runs") is not None:
        kind = "wicket" if ball_payload.get("is_wicket") or ball_payload.get("wicket") else ("extra" if ball_payload.get("is_extra") else "normal")
        ball_runs = int(ball_payload.get("runs") or 0)
        ball_id = ball_payload.get("event_id") or ball_payload.get("id") or (str(over)+":"+str(score)+":"+str(ball_runs)+":"+kind)
        ball_event = {"runs":ball_runs, "kind":kind, "event_id":str(ball_id)}
    return {"score":str(score) if score is not None else None, "runs":int(runs) if runs is not None else None,
            "wickets":int(wickets) if wickets is not None else None, "over":str(over) if over is not None else None,
            "overs_text":str(over) if over is not None else None, "target":target,
            "innings":str(innings) if innings is not None else None,
            "current_batting_team":first(event, ("current_batting_team","batting_team","batsman_team")),
            "first_batting_team":first(event, ("first_batting_team","team_batted_first")),
            "status":str(first(event, ("status","state"), "LIVE")).upper(),
            "last_ball":str(first(event, ("last_ball","last_delivery","ball"), "—")),
            "ball_event":ball_event, "win_a":event.get("win_a"), "win_b":event.get("win_b")}

hub = MatchHub()

async def match_worker(match_id):
    url = WS_TEMPLATE.format(match_id=match_id)
    origin = os.getenv("PROVIDER_ORIGIN", "").strip() or None
    while not hub.stop.is_set():
        try:
            async with websockets.connect(url, origin=origin, ping_interval=20, ping_timeout=20) as ws:
                async for message in ws:
                    payload = json.loads(message)
                    if isinstance(payload, dict):
                        await hub.update_event(match_id, payload)
        except asyncio.CancelledError:
            raise
        except Exception:
            await asyncio.sleep(3)

async def provider_loop():
    if DEMO or not (PERMISSION_OK and FIXTURE_URL.startswith("https://") and WS_TEMPLATE.startswith("wss://")):
        return
    while not hub.stop.is_set():
        try:
            async with httpx.AsyncClient(timeout=12) as client:
                response = await client.get(FIXTURE_URL)
                response.raise_for_status()
                payload = response.json()
            fixtures = payload.get("matches", payload.get("fixtures", [])) if isinstance(payload, dict) else payload
            if not isinstance(fixtures, list):
                raise ValueError("Fixture response must be a list or contain matches/fixtures")
            await hub.replace_fixtures(fixtures)
            ids = [normalize_fixture(x)["id"] for x in fixtures if normalize_fixture(x)]
            for mid in ids[:MAX_STREAMS]:
                if mid not in hub.tasks or hub.tasks[mid].done():
                    hub.tasks[mid] = asyncio.create_task(match_worker(mid))
        except Exception as exc:
            print("[provider] " + type(exc).__name__ + ": " + str(exc))
        await asyncio.sleep(max(5, int(os.getenv("FIXTURE_REFRESH_SECONDS", "15"))))

@asynccontextmanager
async def lifespan(app):
    task = asyncio.create_task(provider_loop())
    yield
    hub.stop.set()
    for worker in hub.tasks.values():
        worker.cancel()
    task.cancel()

app = FastAPI(title="Quantum Cricket Live Center", lifespan=lifespan)
app.mount("/assets", StaticFiles(directory=WEB), name="assets")

@app.get("/")
async def index():
    return FileResponse(WEB / "index.html")

@app.get("/api/health")
async def health():
    enabled = not DEMO and PERMISSION_OK and FIXTURE_URL.startswith("https://") and WS_TEMPLATE.startswith("wss://")
    return {"ok":True, "mode":"PREVIEW" if DEMO else ("LIVE CONNECTOR READY" if enabled else "LIVE DISABLED"),
            "provider_enabled":enabled, "model_loaded":predictor.loaded, "model_error":predictor.load_error,
            "matches":len(await hub.snapshot()), "max_streams":MAX_STREAMS}

@app.get("/api/matches")
async def matches(format: str = "all"):
    rows = await hub.snapshot()
    if format in ("1","5","20"):
        rows = [m for m in rows if str(m.get("overs")) == format]
    return {"matches":rows, "total":len(rows)}

@app.websocket("/ws")
async def ws_endpoint(socket: WebSocket):
    await socket.accept()
    try:
        while True:
            await socket.send_json({"matches":await hub.snapshot(), "sent_at":time.time()})
            await asyncio.sleep(1)
    except WebSocketDisconnect:
        return
