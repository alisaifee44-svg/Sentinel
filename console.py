"""Shared dashboard and service routes for the two runtime options."""
from pathlib import Path
from threading import Thread
import analyst
import diagnostics
import knowledge
import groq_input
import os

ROOT=Path(__file__).parent
lab_page=(ROOT/'index.html').read_text(encoding='utf-8')
brand=lab_page.split('<span id="mask"',1)[1].split('</button>',1)[0]
def shared(start,end):
    return lab_page.split(start,1)[1].split(end,1)[0]


skin='\n'.join(line.split('}',1)[0]+'}' for line in lab_page.splitlines()
                if line.startswith(('@font-face{font-family:',':root[data-palette=')))
skin+='\n'+shared('/* helmet begin */','/* helmet end */')+shared('/* sky begin */','/* sky end */')
motion=shared('// shared motion begin','// shared motion end')
HOME=((ROOT/'console.html').read_text(encoding='utf-8')
      .replace('<!--brand-->','<span id="mask"'+brand)
      .replace('/*skin*/',skin).replace('/*motion*/',motion))
HEADERS={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff',
         'Referrer-Policy':'no-referrer','X-Frame-Options':'DENY',
         'Content-Security-Policy':"default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; font-src data:; img-src 'self' data:"}


def start(registry):
    thread=Thread(target=registry.run,name='Service scheduler',daemon=True)
    thread.start()
    return thread


def configure_environment():
    url,key=os.getenv("QDRANT_URL",""),os.getenv("QDRANT_API_KEY","")
    if url and key:
        knowledge.configure(credentials=(url,key))


def connect(data):
    fields=[data.get(k,'') for k in ('groq','endpoint','key')]
    if any(not isinstance(value,str) for value in fields):
        raise ValueError('Invalid connection fields.')
    groq,url,key=[v.strip() for v in fields]
    if bool(url)!=bool(key):
        raise ValueError('Enter both the cluster endpoint and its database key.')
    if not groq and not url:
        raise ValueError('Enter a Groq key, a Qdrant connection, or both.')
    cleaned=groq_input.clean(groq)
    messages=[]
    with knowledge.LOCK:
        if url:
            knowledge.endpoint(url)
            knowledge.clean_key(key)
            if key==(cleaned or analyst.KEY):
                raise ValueError('Use separate keys for Groq and Qdrant.')
            previous=knowledge.URL,knowledge.KEY,knowledge.ACTIVE,knowledge.STATUS
            try:
                knowledge.configure(credentials=(url,key),initialize=data.get('initialize') is True)
                messages.append(knowledge.STATUS)
                success=knowledge.ACTIVE
            finally:
                if not knowledge.ACTIVE:
                    knowledge.URL,knowledge.KEY,knowledge.ACTIVE,knowledge.STATUS=previous
                    knowledge.REQUEST.note=knowledge.STATUS
            if not success:
                return dict(message=messages[0]+' Existing settings kept.')
        if cleaned:
            if cleaned==knowledge.KEY:
                raise ValueError('Use separate keys for Groq and Qdrant.')
            analyst.KEY=cleaned
            messages.append('Groq key loaded. Use Check Groq to verify it.')
    return dict(message='\n'.join(messages))


def route(registry,data=None):
    if data is None:
        snapshot=registry.list()
        for item in snapshot['services']:
            item['guidance']=diagnostics.explain(item)
        return dict(snapshot,groq=bool(analyst.KEY),qdrant=knowledge.ACTIVE)
    if type(data) is not dict:
        raise ValueError('Invalid request.')
    action=data.get('action')
    if action=='local':
        with knowledge.LOCK:
            analyst.KEY=''
            knowledge.ACTIVE=False
            knowledge.URL=knowledge.KEY=''
            knowledge.STATUS='Using the six built-in guides.'
            knowledge.REQUEST.note=knowledge.STATUS
        return dict(message='Using local guidance and search. Environment settings apply again after a restart.')
    if action=='connect':
        return connect(data)
    if action=='verify':
        return analyst.handle(0,[],{'check_groq':True})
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
        instructions=(
            'Help a service owner investigate HTTP availability. Status 0 means no HTTP response. '
            'These are the most recent probes, oldest first, and optional keyword counts from pasted log lines. '
            'The log window may differ. Distinguish observations from hypotheses. Do not infer a crash from '
            'network failures. Give up to three safe verification steps in plain English under 120 words. '
            'Do not give commands or claim to have made changes.')
        provider=data.get('provider','groq')
        if provider=='ollama':
            return analyst.ollama(evidence,instructions,data.get('model'))
        if provider!='groq':
            raise ValueError('Unknown review provider.')
        return analyst.analyze(evidence,instructions=instructions)
    if action=='delete' and data.get('confirmed') is not True:
        raise ValueError('Confirm deletion.')
    registry.change(ident,action)
    return dict(ok=True)
