"""Local-only Sentinel launcher. Uses the standard library and existing simulation engine."""
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
import json
import os
import re
import sqlite3
import threading
import analyst
import console
from services import Registry
from monitor import lab
CONTAINER = os.getenv("SENTINEL_CONTAINER") == "1"
import webbrowser

from engine import SCENARIOS, investigate, replay, simulate

ROOT = Path(__file__).resolve().parent
DB = Path(os.environ.get("SENTINEL_DB", ROOT / "data" / "history.sqlite3"))
PAGE = (ROOT / "index.html").read_text(encoding="utf-8")
BASELINES = [simulate(item) for item in SCENARIOS]


def prepare():
    DB.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DB)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT, scenario INTEGER NOT NULL,
            created TEXT DEFAULT CURRENT_TIMESTAMP, result TEXT NOT NULL)""")


def history(i):
    with closing(sqlite3.connect(DB)) as db:
        rows = db.execute("SELECT id,created,result FROM runs WHERE scenario=? ORDER BY id", (i,))
        return [dict(json.loads(data), id=rid, created=ts) for rid,ts,data in rows]


class LocalAPI(BaseHTTPRequestHandler):
    def send(self, status, obj, html=False):
        data = (obj if html else json.dumps(obj)).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', ('text/html' if html else 'application/json')+'; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        for name,value in console.HEADERS.items():
            self.send_header(name,value)
        self.end_headers()
        self.wfile.write(data)

    def dispatch(self):
        host = self.headers.get('Host','')
        if host not in ({'127.0.0.1:8080','localhost:8080'} if CONTAINER else {'127.0.0.1:'+str(self.server.server_port)}):
            return self.send(403, {'detail':'Loopback only'})
        if self.headers.get('Origin','http://'+host) != 'http://'+host:
            return self.send(403, {'detail':'Local requests only'})
        path = urlsplit(self.path).path
        if path == '/api/services':
            if self.command == 'GET':
                return self.send(200,console.route(registry))
            if self.command!='POST' or self.headers.get('X-Sentinel')!='services' or self.headers.get_content_type()!='application/json':
                return self.send(403,dict(detail='Use the dashboard.'))
            try:
                n=int(self.headers.get('Content-Length','0'))
                if not 0<n<=4096:
                    raise ValueError
                data=json.loads(self.rfile.read(n))
                if not isinstance(data,dict):
                    raise ValueError
                result=console.route(registry,data)
            except (ValueError,RecursionError) as error:
                return self.send(422,dict(detail=str(error) or 'Invalid request.'))
            return self.send(200,result)
        if path == '/api/lab':
            lab.start()
            if self.command == 'GET':
                return self.send(200, lab.snapshot())
            if self.command != 'POST' or self.headers.get('X-Sentinel') != 'lab' or self.headers.get_content_type() != 'application/json':
                return self.send(403, {'detail':'Use the dashboard'})
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if not 0 < size <= 512:
                    raise ValueError
                result = lab.action(json.loads(self.rfile.read(size)))
            except (ValueError, RecursionError):
                return self.send(409, {'detail':'Experiment changed. Refresh and retry.'})
            return self.send(200, result)
        if self.command == 'GET':
            if path == '/':
                return self.send(200,console.HOME,True)
            if path == '/lab':
                data = dict(baselines=BASELINES, sessions=[history(i) for i in range(3)])
                snapshot = json.dumps(data).replace('<',r'\u003c')
                return self.send(200,PAGE.replace('/*SERVER_DATA*/null',snapshot),True)
            if path == '/api/health':
                return self.send(200,dict(status='ready',database='SQLite',mode='monitor'))
        review = re.fullmatch(r'/api/scenarios/([012])/review', path)
        if review and self.command == 'POST':
            if self.headers.get("X-Sentinel") != "review" or self.headers.get_content_type() != "application/json":
                return self.send(403, {"detail":"Use the local dashboard"})
            try:
                size = int(self.headers.get("Content-Length","0"))
                if not 0 < size <= 16384:
                    raise ValueError
                data = json.loads(self.rfile.read(size))
                idx = int(review[1])
                result = analyst.handle(idx,history(idx),data)
            except (ValueError,RecursionError):
                return self.send(422,{"error":"Use a short question without credentials."})
            return self.send(200,result)
        match = re.fullmatch(r'/api/scenarios/([012])/(runs|investigate)',path)
        if not match:
            return self.send(404,{'detail':'Unknown endpoint'})
        i = int(match[1])
        if match[2] == 'investigate':
            if self.command == 'GET':
                return self.send(200,investigate(i))
            return self.send(405,{'detail':'GET only'})
        if self.command == 'GET':
            return self.send(200,history(i))
        if self.command == 'DELETE':
            with closing(sqlite3.connect(DB)) as db, db:
                n = db.execute("DELETE FROM runs WHERE scenario=?",(i,)).rowcount
            return self.send(200,{'removed':n})
        try:
            size = int(self.headers.get('Content-Length','0'))
            if not 0 < size <= 2048 or self.headers.get_content_type() != 'application/json':
                raise ValueError
            params = json.loads(self.rfile.read(size))
            limits = {'ms':1000,'rps':300,'limit':12}
            if type(params) is not dict or params.keys() != limits.keys():
                raise ValueError
            if not all(type(v) is int and 1 <= v <= limits[k] for k,v in params.items()):
                raise ValueError
        except (ValueError,RecursionError):
            return self.send(422,{'detail':'Invalid simulation settings'})
        result = replay(i,params)
        with closing(sqlite3.connect(DB)) as db, db:
            cur = db.execute("INSERT INTO runs(scenario,result) VALUES(?,?)",(i,json.dumps(result)))
            result['id'] = cur.lastrowid
        self.send(201,result)

    def do_GET(self):
        try:
            self.dispatch()
        except sqlite3.Error as exc:
            print('SQLite error:',exc)
            self.send(500,{'detail':'Database error'})
        except ConnectionError:
            pass

    do_POST = do_DELETE = do_GET


if __name__ == '__main__':
    import sys
    if "--ask-key" in sys.argv:
        from groq_input import read_key
        analyst.KEY = read_key(analyst.KEY, fresh="--fresh-groq" in sys.argv)
    if "--qdrant" in sys.argv:
        import knowledge
        if "--fresh" in sys.argv:
            analyst.KEY = ""
        knowledge.configure(fresh="--fresh" in sys.argv)
    prepare()
    registry=Registry(DB)
    scheduler=console.start(registry)
    with ThreadingHTTPServer(('0.0.0.0',8080) if CONTAINER else ('127.0.0.1',0),LocalAPI) as http:
        address = 'http://127.0.0.1:'+str(http.server_port)
        print('Sentinel is starting at',address,flush=True)
        print('Keep this window open. Press Ctrl+C to stop.')
        if not CONTAINER:
            threading.Timer(.6,webbrowser.open,args=(address,)).start()
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            registry.stop.set()
            scheduler.join(3)
            lab.close()
