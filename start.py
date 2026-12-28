import socket
import threading
import webbrowser
import uvicorn
from server import app


def launch():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        address = "http://127.0.0.1:"+str(sock.getsockname()[1])
        print("Sentinel is starting at", address, flush=True)
        threading.Timer(1.2,webbrowser.open,args=(address,)).start()
        uvicorn.Server(uvicorn.Config(app,access_log=False)).run(sockets=[sock])


if __name__ == "__main__":
    launch()
