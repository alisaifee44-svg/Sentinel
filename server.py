"""Single-user, loopback-only Sentinel API and UI."""
from contextlib import closing
from pathlib import Path
from typing import Annotated
import os
import json
import sqlite3
import analyst

from fastapi import FastAPI, Path as Param, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from engine import SCENARIOS, investigate, replay, simulate

ROOT = Path(__file__).resolve().parent
DB = Path(os.environ.get("SENTINEL_DB", ROOT / "data" / "history.sqlite3"))
DB.parent.mkdir(parents=True, exist_ok=True)
with closing(sqlite3.connect(DB)) as db, db:
    db.execute("""CREATE TABLE IF NOT EXISTS runs (
        id INTEGER PRIMARY KEY AUTOINCREMENT, scenario INTEGER NOT NULL,
        created TEXT DEFAULT CURRENT_TIMESTAMP, result TEXT NOT NULL)""")

app = FastAPI(title="Sentinel AI local lab", version="1.0")
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1","localhost"])
Scenario = Annotated[int, Param(ge=0,le=2)]


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    ms: int = Field(ge=1,le=1000)
    limit: int = Field(ge=1,le=12)
    rps: int = Field(ge=1,le=300)


@app.middleware("http")
async def local_writes(request: Request, call_next):
    if request.method in {"DELETE","POST"}:
        origin = request.headers.get("origin")
        if origin and origin != str(request.base_url).rstrip("/"):
            return JSONResponse({"detail":"Local requests only"}, status_code=403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/api/health")
def health():
    with closing(sqlite3.connect(DB)) as db:
        db.execute("SELECT id FROM runs LIMIT 1").fetchone()
    return {"status":"ready","database":"SQLite","mode":"simulation"}


@app.get("/api/scenarios/{index}/investigate")
def diagnosis(index: Scenario):
    return investigate(index)


@app.get("/api/scenarios/{index}/runs")
def history(index: Scenario):
    with closing(sqlite3.connect(DB)) as db:
        return [dict(json.loads(data),id=rid,created=ts) for rid,ts,data in
                db.execute("SELECT id,created,result FROM runs WHERE scenario=? ORDER BY id",(index,))]


@app.post("/api/scenarios/{index}/runs", status_code=201)
def run(index: Scenario, config: Settings):
    data = replay(index,config.model_dump())
    with closing(sqlite3.connect(DB)) as db, db:
        cur = db.execute("INSERT INTO runs(scenario,result) VALUES(?,?)",(index,json.dumps(data)))
        data["id"] = cur.lastrowid
    return data


@app.delete("/api/scenarios/{index}/runs")
def reset(index: Scenario):
    with closing(sqlite3.connect(DB)) as db, db:
        return {"removed":db.execute("DELETE FROM runs WHERE scenario=?",(index,)).rowcount}


@app.get("/", response_class=HTMLResponse)
def dashboard():
    snapshot = {"baselines":[simulate(c) for c in SCENARIOS],
                "sessions":[history(i) for i in range(3)]}
    payload = json.dumps(snapshot,ensure_ascii=True).replace("<", r"\u003c")
    return (ROOT / "index.html").read_text(encoding="utf-8").replace("/*SERVER_DATA*/null",payload)

@app.post("/api/scenarios/{index}/review")
def review(index: Scenario, payload: dict, request: Request):
    if request.headers.get("X-Sentinel") != "review":
        return JSONResponse({"error":"Use the local dashboard"}, status_code=403)
    try:
        return analyst.handle(index,history(index),payload)
    except ValueError:
        return JSONResponse({"error":"Use a short question without credentials."}, status_code=422)


from monitor import lab


@app.get('/api/lab')
def metrics():
    lab.start()
    return lab.snapshot()


@app.post('/api/lab')
def experiment(request: Request, payload: dict):
    if request.headers.get('X-Sentinel') != 'lab':
        return JSONResponse({'detail':'Use the dashboard'}, status_code=403)
    lab.start()
    try:
        return lab.action(payload)
    except ValueError:
        return JSONResponse({'detail':'Experiment changed. Refresh and retry.'}, status_code=409)
