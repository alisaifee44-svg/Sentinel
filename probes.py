"""One fixed HTTPS target per monitor. Do not follow redirects or read response bodies."""
from http.client import HTTPConnection, HTTPException
from ipaddress import ip_address, ip_network
from urllib.parse import urlsplit
import os
import re
import socket
import ssl
import time


def target(url):
    if not isinstance(url, str) or not 1 <= len(url) <= 512:
        raise ValueError("Enter the full health URL.")
    if not re.fullmatch(r'[a-zA-Z0-9._~:/-]+', url) or '..' in url:
        raise ValueError("Use a simple URL without credentials, query parameters or fragments.")
    parts = urlsplit(url)
    host = parts.hostname or ''
    if (url in os.getenv('SENTINEL_LOCAL_ENDPOINTS', '').split(',')
            and re.fullmatch(r'http://127\.0\.0\.1:[1-9][0-9]{3,4}/[\w./~-]*',url)
            and 1024 <= parts.port <= 65535):
        return host, parts.port, parts.path, False
    if (parts.scheme != 'https' or parts.netloc.lower() not in (host, host+':443')
            or len(host)>253 or not re.fullmatch(r'[a-z]{2,63}',host.split('.')[-1])
            or '.' not in host or not all(re.fullmatch('[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?',x) for x in host.split('.'))):
        raise ValueError("Use a public HTTPS hostname on port 443, or an explicitly permitted local URL.")
    allowed = os.getenv('SENTINEL_HOSTS','').lower().split(',')
    if any(allowed) and host not in allowed:
        raise ValueError("This hostname is outside the operator allowlist.")
    return host, 443, parts.path or '/', True


def public_address(host):
    # Restrict to IPv4 and validate the entire answer set before connecting.
    addresses = [ip_address(item[4][0]) for item in socket.getaddrinfo(
        host, 443, socket.AF_INET, socket.SOCK_STREAM)]
    if not addresses or any(not ip.is_global or ip.is_multicast or ip.is_reserved
                            or ip in ip_network('169.254.0.0/16') or str(ip)=='168.63.129.16'
                            for ip in addresses):
        raise ValueError("Non-public DNS result")
    return str(addresses[0])


def check(url):
    start = time.monotonic()
    code, reason = 0, ''
    try:
        host, port, path, secure = target(url)
        address = public_address(host) if secure else host
        conn = HTTPConnection(host, port, timeout=5)
        try:
            conn.sock = socket.create_connection((address,port),timeout=5)
            if secure:
                conn.sock = ssl.create_default_context().wrap_socket(conn.sock,server_hostname=host)
            conn.request('GET',path,headers={'Host':host if secure else f'{host}:{port}',
                         'Connection':'close','User-Agent':'SentinelHealth/2'})
            with conn.getresponse() as response:
                code = response.status
                if not 200 <= code < 300:
                    reason = 'HTTP '+str(code)
        finally:
            conn.close()
    except socket.gaierror:
        reason = 'DNS lookup failed'
    except ssl.SSLError:
        reason = 'TLS verification failed'
    except TimeoutError:
        reason = 'Timeout'
    except ValueError:
        reason = 'Blocked by target policy'
    except (OSError, HTTPException):
        reason = 'Connection or protocol error'
    return code, round(1000*(time.monotonic()-start)), reason


def bounded_check(url):
    """A wall-clock deadline also covers blocking DNS and slow response headers."""
    import json
    import subprocess
    import sys
    env={key:value for key,value in os.environ.items()
         if key.upper() in ('SYSTEMROOT','WINDIR','PATH','SENTINEL_LOCAL_ENDPOINTS','SENTINEL_HOSTS')}
    try:
        out=subprocess.run([sys.executable,'-I','-S',os.path.abspath(__file__)],
                           input=url.encode('ascii'),stdout=subprocess.PIPE,
                           check=True,timeout=10,env=env)
        return tuple(json.loads(out.stdout))
    except subprocess.TimeoutExpired:
        return 0,10000,'Timeout'
    except (subprocess.SubprocessError,OSError,ValueError):
        raise RuntimeError('Could not run probe worker') from None


if __name__=='__main__':
    import sys
    import json
    print(json.dumps(check(sys.stdin.read())))
