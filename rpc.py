"""Line-delimited JSON between the three services. No host services except Ollama."""
import json
import socket
import socketserver
import os
from pathlib import Path

LIMIT=32*1024*1024

def wire(data):
    return (json.dumps(data,ensure_ascii=False)+'\n').encode()

def call(service, **payload):
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as sock:
        sock.settimeout(45)
        sock.connect(f"/ipc-{service}/api")
        sock.sendall(wire(payload))
        with sock.makefile("rb") as f:
            res=json.loads(f.readline(LIMIT))
    if "error" in res:
        raise RuntimeError(res["error"])
    return res["data"]

def serve(service, handler):
    class Endpoint(socketserver.StreamRequestHandler):
        def handle(self):
            self.request.settimeout(30)
            try:
                data=handler(**json.loads(self.rfile.readline(LIMIT)))
                result=wire({"data":data})
            except Exception as ex:
                result=wire({"error":str(ex)[:500]})
            self.wfile.write(result)
    directory=Path('/ipc-'+service)
    directory.chmod(0o711)
    path=directory/'api'
    path.unlink(missing_ok=True)
    with socketserver.UnixStreamServer(str(path),Endpoint) as server:
        path.chmod(0o660)
        server.serve_forever()
