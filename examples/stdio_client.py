"""Small synchronous test client for the released MCP tools, using their public wire format."""
import json
import os
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def client(vault):
    entry = Path(__file__).resolve().parents[1] / "notebook.py"
    command = [sys.executable, "-X", "utf8", str(entry), "--vault", str(vault.root),
               "--port", str(vault.port), "mcp"]
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                          encoding="utf-8", env={**os.environ, "PYTHONIOENCODING":"utf-8", "INKBOOK_PREVIEW":"file",
                                                 "INKBOOK_TEXTBOOK_OFFLINE":"1"}) as process:
        serial = 0

        def send(payload):
            process.stdin.write(json.dumps({"jsonrpc":"2.0", **payload}) + "\n")
            process.stdin.flush()

        def request(method, params):
            nonlocal serial
            serial += 1
            send({"id":serial, "method":method, "params":params})
            line = process.stdout.readline()
            if not line:
                raise RuntimeError("MCP process exited without a response")
            message = json.loads(line)
            if message.get("id") != serial or "error" in message:
                raise RuntimeError(message)
            return message["result"]

        try:
            init = request("initialize", {"protocolVersion":"2025-06-18", "capabilities":{},
                                          "clientInfo":{"name":"inkbook-acceptance","version":"1.0"}})
            assert init["protocolVersion"] == "2025-06-18"
            send({"method":"notifications/initialized"})
            listed = {tool["name"] for tool in request("tools/list", {})["tools"]}
            assert {"search_notes", "read_note", "insert_blocks", "draw_diagram", "import_image"} <= listed

            def call(name, **arguments):
                result = request("tools/call", {"name":name, "arguments":arguments})
                if result.get("isError"):
                    raise RuntimeError(result["content"][0]["text"])
                return result.get("structuredContent") or json.loads(result["content"][0]["text"])

            yield call
        finally:
            process.stdin.close()
