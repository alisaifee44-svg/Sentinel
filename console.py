"""Shared dashboard and service routes for the two runtime options."""
from pathlib import Path
from threading import Thread
import analyst

ROOT=Path(__file__).parent
lab_page=(ROOT/'index.html').read_text(encoding='utf-8')
brand=lab_page.split('<span id="mask"',1)[1].split('</button>',1)[0]
fonts='\n'.join(line.split('}',1)[0]+'}' for line in lab_page.splitlines()
                if line.startswith('@font-face{font-family:Inter;'))
HOME=(ROOT/'console.html').read_text(encoding='utf-8').replace('<!--brand-->','<span id="mask"'+brand).replace('/*font*/',fonts)
HEADERS={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff',
         'Referrer-Policy':'no-referrer','X-Frame-Options':'DENY',
         'Content-Security-Policy':"default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; font-src data:; img-src 'self' data:"}


def start(registry):
    thread=Thread(target=registry.run,name='Service scheduler',daemon=True)
    thread.start()
    return thread


def route(registry,data=None):
    if data is None:
        return dict(registry.list(),groq=bool(analyst.KEY))
    if type(data) is not dict:
        raise ValueError('Invalid request.')
    action=data.get('action')
    if action=='add':
        if data.get('authorized') is not True:
            raise ValueError('Confirm permission to monitor this endpoint.')
        return dict(id=registry.register(data.get('name'),data.get('url'),data.get('period')))
    ident=data.get('id')
    if type(ident)!=int or not 0<ident<2**63:
        raise ValueError('Select a service.')
    if action=='review':
        tags=data.get('counts')
        if (data.get('approved') is not True or not isinstance(tags,dict)
                or set(tags)-{'Timeout','Database','Memory','Network','Permission','Exception'}
                or any(type(v)!=int or not 0<=v<=50000 for v in tags.values())):
            raise ValueError('Approve the diagnostic summary first.')
        row=next((x for x in registry.list()['services'] if x['id']==ident),None)
        if not row or not row['points']:
            raise ValueError('Wait for the first check.')
        evidence=dict(log_line_counts=tags,recent_checks=[{k:p[k] for k in ('code','ms','reason')}
                      for p in row['points'][-5:]])
        return analyst.analyze(evidence,instructions=(
            'Help a service owner investigate HTTP availability. Status 0 means no HTTP response. '
            'These are the most recent probes, oldest first, and optional keyword counts from pasted log lines. '
            'The log window may differ. Distinguish observations from hypotheses. Do not infer a crash from '
            'network failures. Give up to three safe verification steps in plain English under 120 words. '
            'Do not give commands or claim to have made changes.'))
    if action=='delete' and data.get('confirmed') is not True:
        raise ValueError('Confirm deletion.')
    registry.change(ident,action)
    return dict(ok=True)
