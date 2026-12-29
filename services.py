"""Single-owner monitoring. SQLite keeps samples, transitions and pending email together."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, closing
from email.message import EmailMessage
import logging
import os
import smtplib
import sqlite3
import ssl
import threading
import time

import probes

SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS services (
 id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE COLLATE NOCASE,
 url TEXT UNIQUE, period INTEGER, paused INTEGER DEFAULT 0, generation INTEGER DEFAULT 0,
 due INTEGER DEFAULT 0, bad INTEGER DEFAULT 0, good INTEGER DEFAULT 0,
 state TEXT DEFAULT 'Pending', checked INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS samples (
 service INTEGER REFERENCES services(id) ON DELETE CASCADE, at INTEGER,
 code INTEGER, ms INTEGER, reason TEXT);
CREATE INDEX IF NOT EXISTS recent ON samples(service,at DESC);
CREATE INDEX IF NOT EXISTS expiry ON samples(at);
CREATE TABLE IF NOT EXISTS incidents (
 id INTEGER PRIMARY KEY, service INTEGER REFERENCES services(id) ON DELETE CASCADE,
 opened INTEGER, resolved INTEGER, reason TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS one_open ON incidents(service) WHERE resolved IS NULL;
CREATE TABLE IF NOT EXISTS mail (
 id INTEGER PRIMARY KEY, service INTEGER REFERENCES services(id) ON DELETE CASCADE,
 body TEXT, due INTEGER, attempts INTEGER DEFAULT 0);
"""


def enabled():
    return all(os.getenv('SMTP_'+k) for k in ('HOST','FROM','TO','USER','PASSWORD'))


def notify(body):
    msg = EmailMessage()
    msg['From'], msg['To'] = os.environ['SMTP_FROM'], os.environ['SMTP_TO']
    msg['Subject'] = 'Sentinel | '+body.splitlines()[0]
    msg.set_content(body)
    with smtplib.SMTP_SSL(os.environ['SMTP_HOST'],int(os.getenv('SMTP_PORT','465')),
                          timeout=10,context=ssl.create_default_context()) as client:
        client.login(os.environ['SMTP_USER'],os.environ['SMTP_PASSWORD'])
        client.send_message(msg)


class Registry:
    def __init__(self,path):
        self.path = path
        self.stop = threading.Event()
        self.heartbeat = 0
        with self.db() as db:
            db.executescript(SCHEMA)
            db.execute('UPDATE services SET due=0')
            if os.getenv('SENTINEL_WASITAI')=='1' and db.execute(
                    "INSERT OR IGNORE INTO settings VALUES ('wasitai')").rowcount:
                db.execute('INSERT OR IGNORE INTO services(name,url,period) VALUES(?,?,?)',
                           ('WasItAI homepage','https://was-it-ai.vercel.app/',60))

    @contextmanager
    def db(self,write=False):
        with closing(sqlite3.connect(self.path, timeout=8)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute('PRAGMA foreign_keys=ON')
            db.execute('PRAGMA busy_timeout=8000')
            if write:
                db.execute('BEGIN IMMEDIATE')
            yield db

    def register(self,name,url,period):
        if not isinstance(name,str) or not 1<=len(name.strip())<=60 or not name.isprintable():
            raise ValueError('Enter a service name of up to 60 characters.')
        if type(period)!=int or period not in (15,30,60,300):
            raise ValueError('Choose an available interval.')
        probes.target(url)
        with self.db(True) as db:
            if db.execute('SELECT count(*) FROM services').fetchone()[0]>=25:
                raise ValueError('This instance supports 25 services.')
            try:
                return db.execute('INSERT INTO services(name,url,period) VALUES (?,?,?)',
                                  (name.strip(),url,period)).lastrowid
            except sqlite3.IntegrityError:
                raise ValueError('A service already uses that name or URL.') from None

    def change(self,ident,action):
        with self.db(True) as db:
            if action=='delete':
                result=db.execute('DELETE FROM services WHERE id=?',(ident,))
            elif action in ('pause','resume'):
                result=db.execute("""UPDATE services SET paused=?,generation=generation+1,
                    due=0,checked=0,bad=0,good=0,state=CASE WHEN EXISTS
                    (SELECT 1 FROM incidents WHERE service=? AND resolved IS NULL)
                    THEN 'Down' ELSE 'Pending' END WHERE id=?""",(action=='pause',ident,ident))
            else:
                raise ValueError('Unknown action.')
            if not result.rowcount:
                raise ValueError('Service no longer exists.')

    def record(self,ident,generation,result,now):
        code,ms,reason=result
        with self.db(True) as db:
            item=db.execute('SELECT * FROM services WHERE id=? AND generation=? AND paused=0',
                            (ident,generation)).fetchone()
            if not item:
                return
            db.execute('INSERT INTO samples VALUES (?,?,?,?,?)',(ident,now,code,ms,reason))
            fresh=now-item['checked'] < item['period']*2+10
            bad=(item['bad'] if fresh else 0)+1 if reason else 0
            good=(item['good'] if fresh else 0)+1 if not reason else 0
            down=item['state']=='Down'
            state='Down' if down else ('Suspect' if reason else 'Healthy')
            event=None
            if not down and bad>=2:
                state='Down'
                db.execute('INSERT INTO incidents(service,opened,reason) VALUES(?,?,?)',(ident,now,reason))
                event='Down'
            elif down and good>=2:
                state='Healthy'
                db.execute('UPDATE incidents SET resolved=? WHERE service=? AND resolved IS NULL',(now,ident))
                event='Recovered'
            if event and enabled():
                message=f"{event} · {item['name']}\n{reason or 'Two successful checks'}\n"+time.strftime('%Y-%m-%d %H:%M UTC',time.gmtime(now))
                db.execute('INSERT INTO mail(service,body,due) VALUES(?,?,?)',(ident,message,now))
            db.execute('UPDATE services SET bad=?,good=?,state=?,checked=?,due=? WHERE id=?',
                       (bad,good,state,now,now+item['period'],ident))

    def list(self,now=None):
        now=int(time.time()) if now is None else now
        with self.db() as db:
            db.execute('BEGIN')
            rows=[]
            for item in db.execute('SELECT * FROM services ORDER BY name'):
                obj=dict(item)
                ident=item['id']
                if item['paused']:
                    obj['state']='Paused'
                elif item['checked'] and now-item['checked']>item['period']*2+10:
                    obj['state']='Stale'
                obj['points']=[dict(r) for r in db.execute('SELECT at,code,ms,reason FROM samples WHERE service=? ORDER BY at DESC LIMIT 60',(ident,))][::-1]
                stats=db.execute("SELECT count(*),sum(reason='') FROM samples WHERE service=? AND at>=?",(ident,now-86400)).fetchone()
                obj['count']=stats[0]
                obj['successes']=stats[1] or 0
                obj['availability']=None if not stats[0] else round(100*stats[1]/stats[0],2)
                obj['incidents']=[dict(r) for r in db.execute('SELECT opened,resolved,reason FROM incidents WHERE service=? ORDER BY id DESC LIMIT 50',(ident,))]
                rows.append(obj)
            return dict(services=rows,alerts=enabled(),pending=db.execute('SELECT count(*) FROM mail').fetchone()[0],
                        running=time.monotonic()-self.heartbeat<15 and bool(self.heartbeat))

    def deliver(self,now):
        if not enabled():
            return
        with self.db() as db:
            row=db.execute('SELECT * FROM mail ORDER BY id LIMIT 1').fetchone()
        if not row or row['due']>now:
            return
        try:
            notify(row['body'])
        except (OSError,smtplib.SMTPException,ValueError):
            logging.warning('Email delivery failed. Check SMTP configuration.')
            with self.db(True) as db:
                db.execute('UPDATE mail SET attempts=attempts+1,due=? WHERE id=?',
                           (now+min(900,30*2**min(5,row['attempts'])),row['id']))
        else:
            with self.db(True) as db:
                db.execute('DELETE FROM mail WHERE id=?',(row['id'],))

    def run(self):
        active={}
        cleanup=0
        with ThreadPoolExecutor(6) as pool, ThreadPoolExecutor(1) as mailer:
            mail=None
            while not self.stop.is_set():
                try:
                    now=int(time.time())
                    for ident,(generation,future) in list(active.items()):
                        if future.done():
                            del active[ident]
                            self.record(ident,generation,future.result(),now)
                    with self.db() as db:
                        if now>=cleanup:
                            db.execute('DELETE FROM samples WHERE at<?',(now-7*86400,))
                            db.execute('DELETE FROM incidents WHERE resolved<?',(now-90*86400,))
                            cleanup=now+3600
                        for row in db.execute('SELECT * FROM services WHERE paused=0 AND due<=? ORDER BY due,id',(now,)):
                            if len(active)>=6:
                                break
                            if row['id'] not in active:
                                active[row['id']]=(row['generation'],pool.submit(probes.bounded_check,row['url']))
                    if not mail or mail.done():
                        if mail:
                            mail.result()
                        mail=mailer.submit(self.deliver,now)
                    self.heartbeat=time.monotonic()
                except Exception:
                    logging.exception('Scheduler tick failed')
                    if mail and mail.done():
                        mail=None
                self.stop.wait(.5)
