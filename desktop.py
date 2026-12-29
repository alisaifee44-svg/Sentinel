"""Authenticated single-owner alternative for computers without Docker."""
import os
import socket
import threading
import time
import webbrowser


def main():
    import uvicorn
    os.environ['SENTINEL_AUTH'] = '1'
    from server import DB, app

    smoke = os.getenv('SENTINEL_SMOKE') == '1'
    server = uvicorn.Server(uvicorn.Config(app, host='127.0.0.1', port=8080))
    success = threading.Event()

    def ready():
        try:
            for _ in range(300):
                if server.started:
                    break
                time.sleep(.1)
            else:
                return
            password = (DB.parent / 'owner.key').read_text().strip()
            url = 'http://127.0.0.1:8080/'
            if smoke:
                import base64
                import http.client
                with_auth = 'Basic ' + base64.b64encode(('owner:' + password).encode()).decode()
                for headers, expected in [({}, 401), ({'Authorization': with_auth}, 200)]:
                    conn = http.client.HTTPConnection('127.0.0.1', 8080, timeout=5)
                    conn.request('GET', '/api/services', headers=headers)
                    response = conn.getresponse()
                    assert response.status == expected
                    response.read()
                    conn.close()
            else:
                print('Open', url, '\nUser: owner\nPrivate password:', password,
                      '\nKeep this window open for monitoring. Press Ctrl+C to stop.', flush=True)
                webbrowser.open(url)
            success.set()
        finally:
            if smoke or not success.is_set():
                server.should_exit = True

    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 8080))
        threading.Thread(target=ready, daemon=True).start()
        server.run(sockets=[sock])
    if not success.is_set():
        raise SystemExit('Sentinel startup failed.')


if __name__ == '__main__':
    main()
