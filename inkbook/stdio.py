"""Synchronous MCP stdio transport. A file-only note write never needs a loopback socket."""
import json
import sys

from mcp import types
from mcp.server.fastmcp.tools import Tool
from mcp.shared.version import SUPPORTED_PROTOCOL_VERSIONS


class StdioTools:
    def __init__(self, instructions):
        self.instructions = instructions
        self.tools = {}

    def register(self, fn):
        tool = Tool.from_function(fn)
        self.tools[tool.name] = tool
        return fn

    def reply(self, method, params):
        if method == "initialize":
            requested = params.get("protocolVersion")
            version = requested if requested in SUPPORTED_PROTOCOL_VERSIONS else types.LATEST_PROTOCOL_VERSION
            return {"protocolVersion":version,"capabilities":{"tools":{"listChanged":False}},
                    "serverInfo":{"name":"inkbook","version":"1.0.0"},"instructions":self.instructions}
        if method == "ping":
            return {}
        if method == "tools/list":
            return {"tools":[{"name":t.name,"description":t.description,"inputSchema":t.parameters}
                             for t in self.tools.values()]}
        if method != "tools/call":
            raise LookupError("Method not found")
        name = params.get("name")
        if not isinstance(name, str) or name not in self.tools:
            raise ValueError("Unknown tool")
        tool = self.tools[name]
        try:
            given = params.get("arguments", {})
            if not isinstance(given,dict):
                raise ValueError("工具参数应为对象")
            unknown = set(given) - set(tool.parameters.get("properties", {}))
            if unknown:
                raise ValueError("不支持的参数：" + "、".join(sorted(unknown)))
            args = tool.fn_metadata.arg_model.model_validate(given).model_dump_one_level()
            result = tool.fn(**args)
        except (ValueError, TypeError, OSError, KeyError, RuntimeError) as exc:
            return {"isError":True,"content":[{"type":"text","text":str(exc)}]}
        return {"structuredContent":result,"content":[{"type":"text","text":json.dumps(result,ensure_ascii=False)}]}

    def run(self):
        for line in sys.stdin.buffer:
            if not line.strip():
                continue
            request_id = None
            try:
                msg = json.loads(line)
                if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
                    raise TypeError("Invalid JSON-RPC request")
                if "id" not in msg:
                    continue
                request_id = msg["id"]
                params = msg.get("params", {})
                if not isinstance(params, dict):
                    raise ValueError("Expected an object for params")
                response = {"result":self.reply(msg["method"], params)}
            except json.JSONDecodeError as exc:
                response = {"error":{"code":-32700,"message":str(exc)}}
            except LookupError as exc:
                response = {"error":{"code":-32601,"message":str(exc)}}
            except TypeError as exc:
                response = {"error":{"code":-32600,"message":str(exc)}}
            except ValueError as exc:
                response = {"error":{"code":-32602,"message":str(exc)}}
            print(json.dumps({"jsonrpc":"2.0","id":request_id,**response},ensure_ascii=False), flush=True)
