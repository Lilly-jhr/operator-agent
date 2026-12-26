"""A small MCP client over streamable HTTP. Shortened from our Week 2 harness (harness/world/client.py)."""
import itertools
import json
import threading
import time

import httpx

VERSION = "2025-06-18"
BUSY = {408, 425, 429, 500, 502, 503, 504}


class ToolError(RuntimeError):
    """The other side answered, and said no."""


class McpClient:
    def __init__(self, url, token, timeout=30, tries=3, transport=None, pause=1.0):
        self.url, self.tries, self.pause = url, tries, pause
        self.http = httpx.Client(timeout=httpx.Timeout(timeout, connect=10), transport=transport, headers={
            "Authorization": f"Bearer {token}", "Accept": "application/json, text/event-stream", "MCP-Protocol-Version": VERSION})
        self.ids, self.lock, self.ready = itertools.count(1), threading.Lock(), False

    def call(self, tool, args=None, tries=None, timeout=None):
        """TimeoutError means we do not know whether it happened. ToolError means it did not."""
        r = self._rpc("tools/call", {"name": tool, "arguments": args or {}}, tries, timeout)
        text = "\n".join(c.get("text", "") for c in r.get("content", []) if c.get("type") == "text")
        if r.get("isError"):
            raise ToolError(f"{tool}: {text[:500]}")
        if (s := r.get("structuredContent")) is not None:
            return s["result"] if isinstance(s, dict) and set(s) == {"result"} else s
        try:
            return json.loads(text)
        except ValueError:
            return text

    def tools(self):
        out, cursor = [], None
        while True:
            r = self._rpc("tools/list", {"cursor": cursor} if cursor else {})
            out += r.get("tools", [])
            if not (cursor := r.get("nextCursor")):
                return out

    def _rpc(self, method, params, tries=None, timeout=None):
        with self.lock:
            if not self.ready:
                self._post({"jsonrpc": "2.0", "id": next(self.ids), "method": "initialize", "params": {"protocolVersion": VERSION, "capabilities": {}, "clientInfo": {"name": "operator-agent", "version": "1"}}})
                self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})
                self.ready = True
        return self._post({"jsonrpc": "2.0", "id": next(self.ids), "method": method, "params": params}, tries, timeout)

    def _post(self, body, tries=None, timeout=None):
        last = ""
        for n in range(tries or self.tries):
            if n:
                time.sleep(self.pause * 2 ** (n - 1))
            try:
                r = self.http.post(self.url, json=body, **({"timeout": timeout} if timeout else {}))
            except httpx.TransportError as e:
                last = type(e).__name__
                continue
            if sid := r.headers.get("mcp-session-id"):
                self.http.headers["Mcp-Session-Id"] = sid
            if r.status_code in BUSY:
                last = f"HTTP {r.status_code}"
                continue
            if r.status_code >= 400:
                raise ToolError(f"HTTP {r.status_code}: {r.text[:200]}")
            if "id" not in body:
                return {}
            data = self._read(r)
            if "error" in data:
                raise ToolError(str(data["error"].get("message", data["error"]))[:500])
            return data.get("result", {})
        raise TimeoutError(last)

    @staticmethod
    def _read(r):
        if "text/event-stream" not in r.headers.get("content-type", ""):
            return r.json() if r.content else {}
        found = {}
        for block in r.text.replace("\r\n", "\n").split("\n\n"):
            line = "\n".join(x[5:].lstrip() for x in block.splitlines() if x.startswith("data:"))
            if line and ({"result", "error"} & set(d := json.loads(line))):
                found = d
        return found
