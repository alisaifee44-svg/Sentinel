"""Bounded, loopback-only experiment. Only explicit user actions change the fault."""
from collections import deque
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock, Thread, Event
import os
import sqlite3
import time
import analyst


def memory_mb():
    try:
        if os.name == 'nt':
            import ctypes as c
            class Counters(c.Structure):
                _fields_ = [('cb', c.c_uint32), ('faults', c.c_uint32)] + [
                    (name, c.c_size_t) for name in 'peak rss a b c d e f'.split()]
            data = Counters()
            data.cb = c.sizeof(data)
            if c.windll.psapi.GetProcessMemoryInfo(c.c_void_p(-1), c.byref(data), data.cb):
                return round(data.rss / 1048576, 1)
        elif Path('/proc/self/statm').exists():
            pages = int(Path('/proc/self/statm').read_text().split()[1])
            return round(pages * os.sysconf('SC_PAGE_SIZE') / 1048576, 1)
    except (OSError, AttributeError, IndexError, ValueError):
        pass
    return None


class Checkout(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != '/checkout':
            return self.send_error(404)
        fault = self.server.lab.fault
        if fault == 'delay':
            time.sleep(.45)
        if fault == 'outage':
            return self.send_error(503)
        with self.server.sql_lock:
            total = self.server.db.execute('SELECT sum(price * qty) FROM cart').fetchone()[0]
        self.send_response(200)
        self.end_headers()
        self.wfile.write(str(total).encode())

    def log_message(self, *args):
        pass


class Lab:
    def __init__(self):
        self.lock = Lock()
        self.fault = 'normal'
        self.version = 0
        self.samples = deque(maxlen=60)
        self.events = deque(maxlen=8)
        self.stop = Event()
        self.started = False
        self.deadline = 0

    def start(self):
        with self.lock:
            if self.started:
                return
            self.server = ThreadingHTTPServer(('127.0.0.1', 0), Checkout)
            self.server.lab = self
            self.server.sql_lock = Lock()
            self.server.db = sqlite3.connect(':memory:', check_same_thread=False)
            self.server.db.executescript('CREATE TABLE cart(price,qty); INSERT INTO cart VALUES (120,2),(60,1);')
            self.started = True
            self.worker = Thread(target=self.poll, daemon=True)
            Thread(target=self.server.serve_forever, daemon=True).start()
            self.worker.start()

    def close(self):
        if self.started:
            self.stop.set()
            self.worker.join(3)
            self.server.shutdown()
            self.server.server_close()
            self.server.db.close()

    def change(self, fault, event):
        self.fault = fault
        self.version += 1
        self.deadline = time.monotonic() + 90
        self.events.appendleft(time.strftime('%H:%M:%S', time.gmtime()) + ' UTC · ' + event)

    def poll(self):
        prev, cpu = time.monotonic(), time.process_time()
        while not self.stop.is_set():
            start = time.monotonic()
            with self.lock:
                if self.fault != 'normal' and start >= self.deadline:
                    self.change('normal', '90 s safety reset')
                version = self.version
            client = HTTPConnection('127.0.0.1', self.server.server_port, timeout=1.5)
            status = 0
            try:
                client.request('GET', '/checkout')
                res = client.getresponse()
                status = res.status
                if res.read() != b'300' and status == 200:
                    status = 502
            except (OSError, HTTPException):
                status = 0
            finally:
                client.close()
            now, used = time.monotonic(), time.process_time()
            point = dict(ms=round((now-start)*1000, 1), status=status, version=version,
                         cpu=round(100*(used-cpu)/max(.001,now-prev), 1), mb=memory_mb())
            prev, cpu = now, used
            with self.lock:
                if version == self.version:
                    self.samples.append(point)
            self.stop.wait(max(.05, 1-(now-start)))

    def snapshot(self):
        with self.lock:
            points = list(self.samples)
            current = [p for p in points if p['version'] == self.version]
            state = 'Measuring'
            if current:
                if current[-1]['status'] != 200:
                    state = 'Unavailable'
                elif current[-1]['ms'] >= 300:
                    state = 'Slow checkout'
                elif len(current) >= 3 and all(p['status']==200 and p['ms']<300 for p in current[-3:]):
                    state = 'Healthy'
                else:
                    state = 'Verifying'
            return dict(points=points, state=state, version=self.version, fault=self.fault,
                        events=list(self.events), groq=bool(analyst.KEY),
                        remaining=max(0, round(self.deadline-time.monotonic())) if self.fault!='normal' else 0)

    def action(self, data):
        if type(data) is not dict or type(data.get('version')) is not int:
            raise ValueError
        action = data.get('action')
        with self.lock:
            if data['version'] != self.version:
                raise ValueError
            if action in ('delay','outage') and self.fault == 'normal':
                self.change(action, 'Started ' + action)
            elif action == 'restore' and self.fault != 'normal' and data.get('approved') is True:
                self.change('normal', 'Operator approved restore')
            elif action == 'review' and data.get('approved') is True and self.fault != 'normal':
                evidence = dict(fault=self.fault, samples=[
                    dict(ms=p['ms'], status=p['status']) for p in self.samples if p['version']==self.version][-5:])
                if not evidence['samples']:
                    raise ValueError
            else:
                raise ValueError
        if action == 'review':
            return analyst.analyze(evidence, instructions=(
                'Review these local checkout lab HTTP probes. In under 70 words explain the fault, '
                'recommend removing the injected fault with human approval and checking three HTTP 200 '
                'responses under 300 ms. Do not claim recovery, give commands or invent observations.'))
        return self.snapshot()


lab = Lab()
