"""Feed browser requests to the production HTTP handler when test runners disable loopback TCP."""
import base64
import io
import json
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from inkbook.exporter import export_bytes
from inkbook.store import Vault
from inkbook.viewer import Handler


class Wire:
    def __init__(self, raw):
        self.request = io.BytesIO(raw)
        self.response = io.BytesIO()

    def makefile(self, *_args):
        return self.request

    def sendall(self, data):
        self.response.write(data)


def exchange(host, message):
    body = base64.b64decode(message.get("body", ""))
    headers = dict(message["headers"])
    headers.update({"host":f"127.0.0.1:{host.server_port}", "content-length":str(len(body))})
    head = [f'{message["method"]} {message["path"]} HTTP/1.0', *[f"{k}: {v}" for k,v in headers.items()]]
    wire = Wire(("\r\n".join(head) + "\r\n\r\n").encode("latin1") + body)
    Handler(wire, ("127.0.0.1", 0), host)
    meta, _, data = wire.response.getvalue().partition(b"\r\n\r\n")
    first, *lines = meta.decode("latin1").split("\r\n")
    response_headers = dict(line.split(": ", 1) for line in lines)
    return {"status":int(first.split()[1]), "headers":response_headers,
            "body":base64.b64encode(data).decode("ascii")}


if __name__ == "__main__":
    vault = Vault(sys.argv[1], 8765)
    server = SimpleNamespace(v=vault, server_port=vault.port, export=lambda args:export_bytes(vault,args))
    for line in sys.stdin.buffer:
        msg = json.loads(line)
        try:
            response = exchange(server, msg)
        except Exception as error:
            response = {"error":str(error)}
        print(json.dumps({"id":msg["id"], **response}), flush=True)
