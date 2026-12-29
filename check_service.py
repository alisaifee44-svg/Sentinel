"""One opt-in external integration check against the owner's public homepage."""
import time
import json
import base64
import os
from urllib.request import Request,urlopen


def services(data=None):
    req=Request('http://127.0.0.1:8080/api/services',
                data=json.dumps(data).encode() if data else None,
                headers={'X-Sentinel':'services','Content-Type':'application/json'})
    if os.getenv('OWNER_KEY'):
        token=base64.b64encode(('owner:'+os.environ['OWNER_KEY']).encode()).decode()
        req.add_header('Authorization','Basic '+token)
    with urlopen(req,timeout=6) as response:
        return json.load(response)


if __name__=='__main__':
    ident=services(dict(action='add',name='WasItAI homepage',url='https://was-it-ai.vercel.app/',
                        period=300,authorized=True))['id']
    try:
        for _ in range(45):
            row=next(x for x in services()['services'] if x['id']==ident)
            if row['points']:
                result=row['points'][-1]
                print('WasItAI probe',result,flush=True)
                if result['reason']:
                    raise RuntimeError(result['reason'])
                break
            time.sleep(.5)
        else:
            raise RuntimeError('No probe recorded')
    finally:
        services(dict(action='delete',id=ident,confirmed=True))
