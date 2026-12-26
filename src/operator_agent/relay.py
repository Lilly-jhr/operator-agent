"""Relay transport: we connect out to Sim Hours and ask for work, so no public address is needed.

Loop: endpoint_inbox_next, handle, endpoint_reply, endpoint_inbox_ack. Slow items are acknowledged first, because an item that is
neither answered nor acknowledged comes again after 30 seconds. The relay key is the authentication; nothing is signed.
"""
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from .door import WAIT, BadCall
from .mcp import ToolError

QUICK = {"describe", "status", "stop"}


def seconds_left(item):
    """deadline_ms is a clock time in milliseconds or a length; deadline is an ISO time. Without either, the usual minute."""
    ms = item.get("deadline_ms")
    if isinstance(ms, (int, float)) and ms > 0:
        return ms / 1000 - time.time() if ms > 1e12 else ms / 1000
    try:
        return datetime.fromisoformat(item["deadline"].replace("Z", "+00:00")).timestamp() - time.time()
    except (KeyError, AttributeError, ValueError):
        return 60


class Relay:
    def __init__(self, client, door, pollers=2, wait_s=20):
        self.client, self.door, self.pollers, self.wait_s = client, door, pollers, wait_s
        self.end, self.seen, self.lock = threading.Event(), {}, threading.Lock()
        self.hands = ThreadPoolExecutor(16, "item")

    def run(self):
        for item in self.door.owed():       # taken by a process that died before it could answer
            self.hands.submit(self._handle, item)
        threads = [threading.Thread(target=self._poll, daemon=True) for _ in range(self.pollers)]
        for t in threads:
            t.start()
        try:
            while not self.end.wait(0.5):
                pass
        finally:
            self.end.set()
            self.hands.shutdown(wait=True)

    def _poll(self):
        pause = 1
        while not self.end.is_set():
            try:
                item = (self.client.call("endpoint_inbox_next", {"wait_s": self.wait_s}, tries=1) or {}).get("item")
                pause = 1
            except Exception as e:  # noqa: BLE001  the line may drop at any time; keep asking
                print(f"relay: {type(e).__name__}: {str(e)[:120]}; again in {pause} s", flush=True)
                self.end.wait(pause)
                pause = min(pause * 2, 30)
                continue
            if item:
                self.hands.submit(self._handle, item)

    def _handle(self, item):
        id = item.get("message_id")
        if not id:
            return
        with self.lock:
            again = id in self.seen
            reply = self.seen.setdefault(id, None)
        if again and reply is None:
            return self._send("endpoint_inbox_ack", {"message_id": id})      # still being worked on
        if not again:
            tool, args = ("describe", {}) if item.get("kind") == "health" else (item.get("tool"), item.get("args") or {})
            if tool not in QUICK:
                self.door.owe(id, item)
                self._send("endpoint_inbox_ack", {"message_id": id})
            left = seconds_left(item) - 5
            try:
                if item.get("kind") not in ("call", "health"):
                    raise BadCall(f"unsupported item kind {item.get('kind')}")
                reply = {"output": self.door.call(tool, args, min(WAIT, left))}
            except Exception as e:  # noqa: BLE001  the caller needs an answer, not silence
                reply = {"error": {"code": getattr(e, "code", "internal_error"), "message": str(e)[:300]}}
            with self.lock:
                self.seen[id] = reply
        if self._hand_in({"message_id": id, **reply}):
            self.door.paid(id)
        if (item.get("tool") in QUICK) or item.get("kind") == "health":
            self._send("endpoint_inbox_ack", {"message_id": id})

    def _hand_in(self, reply, patience=180):
        """The work is done, so the answer must arrive, also when the line is down for a minute. A second copy of an answer changes nothing."""
        end, pause = time.time() + patience, 0.5
        while not self.end.is_set() and time.time() < end:
            try:
                self.client.call("endpoint_reply", reply, tries=1, timeout=8)
                return True
            except ToolError as e:      # it arrived, and is no longer wanted
                print(f"relay: the answer was refused: {str(e)[:120]}", flush=True)
                return True
            except Exception as e:  # noqa: BLE001
                print(f"relay: the answer did not arrive ({type(e).__name__}: {str(e)[:80]}); again in {pause} s", flush=True)
                self.end.wait(pause)
                pause = min(pause * 2, 4)
        return False

    def _send(self, tool, args):
        try:
            return self.client.call(tool, args)
        except Exception as e:  # noqa: BLE001
            print(f"relay: {tool} failed: {type(e).__name__}: {str(e)[:120]}", flush=True)
