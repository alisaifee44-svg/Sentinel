"""Small versioned runbook index. Only bundled guides are eligible for review."""
import json
import math
import socket
import ssl
from threading import local, RLock
import os
import re
from collections import Counter
from getpass import getpass
from urllib import request, error, parse

GUIDES = [
    ("Query latency", "When query time rises but traffic stays constant, each lookup holds a connection longer. Compare timings across the change. Replay the earlier query duration at the same request rate before adding capacity."),
    ("Connection pool limit", "A reduced connection pool limit queues requests even when queries are fast. Compare the old and new limits. Restore the original connection count in the simulation and verify the error rate."),
    ("Traffic surge", "If traffic doubles while query time is stable, compare demand with throughput. Test additional connections under peak traffic. Reducing demand may hide overload and cannot prove peak recovery."),
    ("Timeout diagnosis", "A timeout after a 100 ms pool wait indicates queue pressure. Compare the first timeout to the configuration change. The queue deadline is distinct from the time a query takes to execute."),
    ("Capacity estimate", "Estimate nominal capacity by multiplying available connections by 1000 and dividing by query duration in milliseconds. Timing variation can still cause failures near that limit."),
    ("Recovery verification", "Compare timeouts and request counts before and after the test. Aim for less than one percent errors at the original traffic level. A passing synthetic test does not establish live recovery.")
]
CONTEXT = ["query latency time rises longer lookup", "connection pool limit reduced original count",
           "traffic surge doubles peak demand"]
STOP = set("a the an and or if on is of what do how why to at by in can should this it for i".split())


def tokens(text):
    return [t for t in re.findall('[a-z0-9]+', text.lower()) if t not in STOP]


DOCS = [tokens(title+' '+title+' '+text) for title,text in GUIDES]
VOCAB = sorted({term for doc in DOCS for term in doc})
WEIGHTS = [1+math.log((1+len(DOCS))/(1+sum(word in d for d in DOCS))) for word in VOCAB]


def vector(terms):
    counts = Counter(terms)
    v = [counts[t]*w for t,w in zip(VOCAB, WEIGHTS)]
    length = math.sqrt(sum(x*x for x in v)) or 1
    return [round(x/length,7) for x in v]


VECTORS = [vector(d) for d in DOCS]
COLLECTION = "sentinel_checkout_guides_v1"
PATH = "/collections/"+COLLECTION
URL = ""
KEY = ""
ACTIVE = False
LOCK = RLock()
STATUS = "Local guides active. Open Services and choose Connections to enable Qdrant."
REQUEST = local()


def status():
    return getattr(REQUEST, "note", STATUS)


def explain(exc, stage):
    if isinstance(exc, error.HTTPError):
        text = {401:"Database key rejected. Use the key for this cluster.",
                403:"Access denied. Check the database key permissions and network allowlist.",
                404:"Endpoint or collection missing. Check the cluster URL and collection.",
                409:"Collection already exists. Restart to validate it.",
                429:"Rate limited. Wait and retry."}.get(exc.code, "Check cluster availability and the REST endpoint.")
        return f"HTTP {exc.code} / {stage}. {text}"
    reason = getattr(exc, 'reason', exc)
    if isinstance(reason, ssl.SSLError):
        return "Q05 / TLS verification failed. Check the cluster hostname, system clock and trusted certificates."
    if isinstance(reason, socket.gaierror):
        return "Q06 / Could not resolve the cluster hostname. Check the URL and DNS."
    if isinstance(reason, TimeoutError):
        return f"Q07 / Timeout during {stage}. Check network access and cluster availability."
    if isinstance(reason, OSError):
        return f"Q08 / Connection failed during {stage}. Check the cluster status and REST port."
    if stage == "cluster URL":
        return "Q01 / Invalid cluster URL. Paste the HTTPS cluster endpoint, not a dashboard link."
    if isinstance(exc, UnicodeError):
        return "Q09 / Invalid characters. Copy the endpoint and Database API key again."
    return f"Q10 / Unexpected response during {stage}. Check the collection format and cluster version."



class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def endpoint(raw):
    raw = raw.strip().strip('"').strip("'")
    if "://" not in raw:
        raw = "https://" + raw
    p = parse.urlsplit(raw)
    if (p.scheme != "https" or not re.fullmatch(r'[a-z0-9.-]+\.cloud\.qdrant\.io',p.hostname or '')
            or p.port not in (None,443,6333) or p.path not in ('','/') or p.username is not None
            or p.query or p.fragment):
        raise ValueError("Use the HTTPS cluster endpoint from Qdrant Cloud.")
    return "https://"+p.hostname+":"+str(p.port or 6333)


def call(method, suffix="", body=None):
    req = request.Request(URL+PATH+suffix, method=method,
        headers={"api-key":KEY,"Content-Type":"application/json"},
        data=None if body is None else json.dumps(body).encode())
    with request.build_opener(NoRedirect).open(req,timeout=8) as res:
        return json.load(res)["result"]


def create_new():
    if call("PUT","",{"vectors":{"size":len(VOCAB),"distance":"Cosine"}}) is not True:
        raise ValueError("Collection creation failed.")
    points = [{"id":i,"vector":v,"payload":{"title":title,"text":text}}
              for i,((title,text),v) in enumerate(zip(GUIDES,VECTORS),1)]
    call("PUT","/points?wait=true",{"points":points})


def validate(point):
    i = point["id"]
    if type(i) is not int or not 1 <= i <= len(GUIDES):
        raise ValueError("Unknown source.")
    title,text = GUIDES[i-1]
    if point.get("payload") != {"title":title,"text":text}:
        raise ValueError("Unrecognized guide.")
    return dict(source=f"RB-{i:02}",title=title,excerpt=text)


def remote(v):
    points = call("POST","/points/query",{"query":v,"limit":2,"with_payload":True})["points"]
    if len(points)!=2:
        raise ValueError("Index incomplete.")
    return [validate(p) for p in points]


def clean_key(raw):
    if raw.strip()=="\x16":
        raise ValueError("Paste did not reach the terminal. Try right-click or Shift+Insert.")
    text = raw.strip()
    if not text:
        return ""
    # Strip invisible clipboard formatting without altering case or punctuation.
    text = text.translate(dict.fromkeys(map(ord, "\ufeff\u200b\u200c\u200d\u2060"))).strip()
    for left,right in (('"','"'), ("'", "'"), ("“","”"), ("‘","’")):
        if text.startswith(left) and text.endswith(right):
            text=text[1:-1].strip()
            break
    if text.startswith("gsk_"):
        raise ValueError("A Groq key was pasted. Use the cluster Database API key.")
    if "…" in text or "..." in text or "*" in text:
        raise ValueError("This looks like a shortened or masked key. Copy the full original value.")
    if not text or not text.isascii() or not text.isprintable() or " " in text:
        raise ValueError("Unexpected whitespace or non-ASCII characters. Copy the key alone on one line.")
    return text


def prompt_key():
    if os.name == "nt":
        try:
            import tkinter as tk
            from tkinter import simpledialog
        except ImportError:
            pass
        else:
            try:
                root=tk.Tk()
                root.withdraw()
                try:
                    return simpledialog.askstring("Sentinel | Qdrant",
                        "Paste the full Qdrant Database API key here (Ctrl+V).\n"
                        "The key is hidden. Cancel to use local search.", show="*",parent=root) or ""
                finally:
                    root.destroy()
            except tk.TclError:
                pass
    return getpass("Database API key (hidden; try right-click to paste on Windows): ")


def configure(fresh=False, *, credentials=None, initialize=False):
    with LOCK:
        return _configure(fresh,credentials,initialize)


def _configure(fresh,credentials,initialize):
    global URL, KEY, ACTIVE, STATUS
    ACTIVE = False
    KEY = URL = ""
    stage = "cluster URL"
    def report(text):
        global STATUS
        STATUS = text
        REQUEST.note = text
        print(text, flush=True)

    try:
        raw = credentials[0] if credentials is not None else (not fresh and os.getenv("QDRANT_URL")) or input("Qdrant Cloud cluster URL (Enter skips): ")
        if not raw.strip():
            return report("Q02 / No cluster URL entered. Restart and enter your cluster endpoint.")
        URL = endpoint(raw)
        stage = "database key"
        saved = credentials[1] if credentials is not None else "" if fresh else os.getenv("QDRANT_API_KEY","")
        for attempt in range(3):
            try:
                KEY = clean_key(saved if credentials is not None else saved or prompt_key())
                break
            except ValueError as exc:
                if credentials is not None:
                    return report("Q03 / Invalid database key format.")
                saved = ""
                report("Q03 / "+str(exc))
        else:
            return
        if not KEY:
            return report("Q03 / No database key entered. Restart with the Qdrant Database API key.")
        print("Input accepted. Checking the cluster now...",flush=True)
        stage = "collection lookup"
        try:
            info = call("GET")
        except error.HTTPError as exc:
            if exc.code != 404:
                raise
            print("Create "+COLLECTION+" and upload six built-in guides and their vectors?")
            choice = ("yes" if initialize else "no") if credentials is not None else input("Type YES to create or press Enter for local search: ").strip().lower()
            if choice not in ("yes","y"):
                return report("Q04 / Collection creation skipped. Select the creation checkbox in Connections to initialize.")
            stage = "collection creation or guide upload"
            create_new()
            stage = "collection verification"
            info = call("GET")
        stage = "vector configuration"
        if info["config"]["params"]["vectors"]["size"] != len(VOCAB):
            return report("Q11 / Existing collection has a different vector size. No existing points changed.")
        stage = "guide verification"
        points = call("POST","/points",{"ids":list(range(1,len(GUIDES)+1)),"with_payload":True})
        if len(points)!=len(GUIDES):
            return report(f"Q12 / Found {len(points)} of 6 required guides. Setup is incomplete. Existing collection left unchanged.")
        if {validate(p)['source'] for p in points} != {f"RB-{i:02}" for i in range(1,7)}:
            return report("Q13 / Existing guide IDs differ from the bundled set.")
        stage = "vector search"
        remote(VECTORS[0])
        ACTIVE = True
        report("Qdrant connected / All six guides and vector search verified.")
    except (ValueError,OSError,KeyError,TypeError,EOFError) as exc:
        report(explain(exc,stage))


def search(index, question):
    with LOCK:
        return _search(index,question)

def _search(index, question):
    v = vector(tokens(CONTEXT[index]+' '+CONTEXT[index])+tokens(question)[:40])
    REQUEST.note = STATUS
    if ACTIVE:
        try:
            guides = remote(v)
            REQUEST.note = "Retrieved two guides from Qdrant Cloud."
            return "Qdrant",guides
        except (ValueError,OSError,KeyError,TypeError) as exc:
            REQUEST.note = explain(exc,"vector search")+" Refresh the brief to retry."
    scores = [sum(a*b for a,b in zip(v,d)) for d in VECTORS]
    top = sorted(range(len(GUIDES)),key=lambda i:(-scores[i],i))[:2]
    return ("Local fallback" if ACTIVE else "Local index"), [
        dict(source=f"RB-{i+1:02}",title=GUIDES[i][0],excerpt=GUIDES[i][1]) for i in top]
