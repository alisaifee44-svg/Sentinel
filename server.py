"""Single-user, loopback-only Sentinel API and UI."""
from contextlib import closing
from pathlib import Path
from typing import Annotated
import os
import json
import sqlite3
import analyst
import base64
import secrets
from contextlib import asynccontextmanager
from services import Registry
import console
import time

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

@asynccontextmanager
async def lifespan(app):
    app.state.auth=None
    if os.getenv("SENTINEL_AUTH")=="1":
        secret=DB.parent/"owner.key"
        if not secret.exists():
            with open(os.open(secret,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),"w") as f:
                f.write(secrets.token_urlsafe(24))
        key=secret.read_text().strip()
        if len(key)<24:
            raise RuntimeError("Owner key is missing or too short")
        app.state.auth=b"Basic "+base64.b64encode(("owner:"+key).encode())
    console.configure_environment()
    app.state.registry=Registry(DB)
    scheduler=console.start(app.state.registry)
    try:
        yield
    finally:
        app.state.registry.stop.set()
        scheduler.join(4)
        lab.close()


app = FastAPI(title="Sentinel AI", version="2.0",lifespan=lifespan,docs_url=None,redoc_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1","localhost"])
Scenario = Annotated[int, Param(ge=0,le=2)]


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    ms: int = Field(ge=1,le=1000)
    limit: int = Field(ge=1,le=12)
    rps: int = Field(ge=1,le=300)


@app.middleware("http")
async def local_writes(request: Request, call_next):
    if request.url.path!="/api/health" and app.state.auth:
        if not secrets.compare_digest(request.headers.get("authorization","").encode(),app.state.auth):
            return JSONResponse({"detail":"Owner login required"},status_code=401,
                                headers={"WWW-Authenticate":'Basic realm="Sentinel owner"',"Cache-Control":"no-store"})
    if request.method in {"DELETE","POST"}:
        length=request.headers.get("content-length","0")
        if request.method=="POST" and (not length.isdecimal() or not 0<int(length)<=16384):
            return JSONResponse({"detail":"Invalid body size"},status_code=413)
        origin = request.headers.get("origin")
        if origin and origin != str(request.base_url).rstrip("/"):
            return JSONResponse({"detail":"Local requests only"}, status_code=403)
    response = await call_next(request)
    response.headers.update(console.HEADERS)
    return response


@app.get("/api/health")
def health():
    with closing(sqlite3.connect(DB)) as db:
        db.execute("SELECT id FROM runs LIMIT 1").fetchone()
    if time.monotonic()-app.state.registry.heartbeat>15:
        return JSONResponse({"status":"scheduler unavailable"},status_code=503)
    return {"status":"ready","database":"SQLite","mode":"monitor"}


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
def home():
    return console.HOME


@app.get('/api/services')
def services():
    return console.route(app.state.registry)


@app.post('/api/services')
def manage(payload:dict,request:Request):
    if request.headers.get("X-Sentinel")!="services":
        return JSONResponse({"detail":"Use the dashboard."},status_code=403)
    try:
        return console.route(app.state.registry,payload)
    except ValueError as error:
        return JSONResponse({"detail":str(error)},status_code=422)


@app.get('/lab',response_class=HTMLResponse)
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
