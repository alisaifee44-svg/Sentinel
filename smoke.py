"""Exercise a disposable local Compose deployment."""
import json
import time
from urllib.request import Request, urlopen


def call(**data):
    req = Request('http://127.0.0.1:8080/api/lab',
                  data=json.dumps(data).encode() if data else None,
                  headers={'X-Sentinel':'lab','Content-Type':'application/json'})
    with urlopen(req, timeout=3) as res:
        return json.load(res)


def wait(state):
    for _ in range(20):
        if call()['state'] == state:
            print(state)
            return
        time.sleep(.4)
    raise RuntimeError(state)


if __name__ == '__main__':
    for fault, state in [('delay','Slow checkout'),('outage','Unavailable')]:
        version = call(action=fault,version=call()['version'])['version']
        try:
            wait(state)
        finally:
            call(action='restore',version=version,approved=True)
        wait('Healthy')
