"""The front door against a stand-in for Sim Hours, over real HTTP."""
import json
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from operator_agent.door import BadCall, Door, Listener
from operator_agent.mcp import McpClient
from operator_agent.relay import Relay

KEY = "swrelay.v1.test"


class SimHours:
    """Relay inbox and world in one small MCP server."""

    def __init__(self):
        self.inbox, self.replies, self.acks, self.offered, self.line_down = [], {}, set(), [], 0
        me = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if self.headers["Authorization"] not in (f"Bearer {KEY}", "Bearer world-token"):
                    self.send_response(401)
                    self.end_headers()
                    return
                if me.line_down and (body.get("params") or {}).get("name") == "endpoint_reply":
                    me.line_down -= 1
                    self.close_connection = True
                    return
                out = {"jsonrpc": "2.0", "id": body.get("id"), "result": me.rpc(body)}
                data = json.dumps(out).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.server.server_port}/mcp"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def rpc(self, body):
        if body["method"] == "tools/list":
            return {"tools": [{"name": "mail_send", "inputSchema": {"type": "object"}}]}
        if body["method"] != "tools/call":
            return {}
        name, a = body["params"]["name"], body["params"]["arguments"]
        if name == "endpoint_inbox_next":
            end = time.time() + 0.3
            while not self.inbox and time.time() < end:
                time.sleep(0.01)
            return {"structuredContent": {"item": self.inbox.pop(0) if self.inbox else None}}
        if name == "endpoint_reply":
            first = a["message_id"] not in self.replies
            self.replies.setdefault(a["message_id"], a)
            return {"structuredContent": {"status": "accepted" if first else "duplicate"}}
        self.acks.add(a["message_id"])
        return {"structuredContent": {"acked": True}}

    def ask(self, id, tool, args=None, kind="call", wait=5):
        self.inbox.append({"message_id": id, "kind": kind, "tool": tool, "args": args or {}, "deadline_ms": (time.time() + 60) * 1000})
        end = time.time() + wait
        while id not in self.replies and time.time() < end:
            time.sleep(0.01)
        return self.replies[id].get("output") or self.replies[id]


def start(sim, run="r1"):
    return {"run_id": run, "client_name": "Client", "brief": "Sell well.", "goal": {"text": "calls", "measure": "6"},
            "world": {"mcp_url": sim.url, "operator_token": "world-token", "expires_at": "2099-01-01T00:00:00Z"}, "virtual_now": "2026-12-25T06:00:00Z"}


def event(id, kind="tick", **payload):
    return {"event_id": id, "kind": kind, "virtual_now": "2026-12-25T07:00:00Z", "payload": payload}


@pytest.fixture
def sim():
    s = SimHours()
    yield s
    s.server.shutdown()


def test_the_whole_contract_over_the_relay(sim, tmp_path):
    door = Door(tmp_path, Listener)
    relay = Relay(McpClient(sim.url, KEY, pause=0.01), door, wait_s=1)
    threading.Thread(target=relay.run, daemon=True).start()
    d = sim.ask("h", "describe", kind="health")
    assert (d["contract"], d["contract_version"]) == ("operator", "1") and {"name", "version"} <= set(d)
    assert sim.ask("a", "start_session", start(sim)) == {"accepted": True}
    first = sim.ask("b", "deliver", event("e1", "mail.received", text="hello"))
    assert first["event_id"] == "e1" and first["status"] == "handled"
    assert sim.ask("c", "deliver", event("e1", "mail.received", text="hello")) == first
    assert sim.ask("d", "status")["state"] in ("idle", "working")
    assert sim.ask("e", "stop", {"stop_id": "s", "reason": "test", "virtual_now": "x"}) == {"stopped": True, "open_actions": 0}
    assert sim.ask("f", "status")["state"] == "stopped"
    assert sim.ask("g", "deliver", event("e2"))["status"] == "ignored"
    assert sim.ask("i", "deliver", {"kind": "tick"})["error"]["code"] == "invalid_arguments"
    relay.end.set()
    run = next(p for p in tmp_path.iterdir() if p.is_dir())
    assert len((run / "events.jsonl").read_text().splitlines()) == 1
    assert json.loads((run / "world_tools.json").read_text())[0]["name"] == "mail_send"
    assert "world-token" not in (tmp_path / "door.jsonl").read_text() + (run / "start.json").read_text()


def test_a_call_cut_off_by_a_crash_is_answered_after_the_restart(sim, tmp_path):
    never = threading.Event()

    class Stuck(Listener):
        def deliver(self, event):
            never.wait()
            return "handled", "too late"
    first = Relay(McpClient(sim.url, KEY, pause=0.01), Door(tmp_path, Stuck), wait_s=1)
    threading.Thread(target=first.run, daemon=True).start()
    assert sim.ask("a", "start_session", start(sim)) == {"accepted": True}
    with pytest.raises(KeyError):       # it was taken and nobody answered
        sim.ask("b", "deliver", event("e1", "mail.received", text="hello"), wait=0.5)
    first.end.set()
    door = Door(tmp_path, Listener)
    second = Relay(McpClient(sim.url, KEY, pause=0.01), door, wait_s=1)
    threading.Thread(target=second.run, daemon=True).start()
    end = time.time() + 5
    while "b" not in sim.replies and time.time() < end:
        time.sleep(0.01)
    assert sim.replies["b"]["output"]["status"] == "handled" and "recorded" in sim.replies["b"]["output"]["summary"]
    while door.owed() and time.time() < end:
        time.sleep(0.01)
    assert door.owed() == []
    second.end.set()
    never.set()


def test_an_answer_is_handed_in_again_until_the_line_is_back(sim, tmp_path):
    door = Door(tmp_path, Listener)
    relay = Relay(McpClient(sim.url, KEY, pause=0.01), door, wait_s=1)
    threading.Thread(target=relay.run, daemon=True).start()
    assert sim.ask("a", "start_session", start(sim)) == {"accepted": True}
    sim.line_down = 4
    assert sim.ask("b", "deliver", event("e1"), wait=15)["status"] == "handled" and sim.line_down == 0
    end = time.time() + 3
    while door.owed() and time.time() < end:
        time.sleep(0.01)
    assert door.owed() == []
    relay.end.set()


class Slow:
    done, writes = 0, 0

    def __init__(self, folder, start, stopped):
        self.stopped = stopped

    def begin(self):
        pass

    def deliver(self, e):
        for _ in range(e["payload"].get("steps", 1)):
            time.sleep(0.05)
            if not self.stopped.is_set():
                Slow.writes += 1
        Slow.done += 1
        return "handled", "ok"

    def open_actions(self):
        return 2


def test_a_retry_while_the_first_is_running_does_not_act_twice(sim, tmp_path):
    Slow.done, door, got = 0, Door(tmp_path, Slow), []
    door.call("start_session", start(sim))
    threads = [threading.Thread(target=lambda: got.append(door.call("deliver", event("e", steps=4)))) for _ in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert Slow.done == 1 and got[0] == got[1] == got[2]


def test_an_event_sent_again_after_a_deferral_hears_what_came_of_it(sim, tmp_path):
    class Later(Slow):
        done_now, runs = "", 0

        def deliver(self, e):
            Later.runs += 1
            return "deferred", "parked"

        def finished(self, id):
            return Later.done_now

    door = Door(tmp_path, Later)
    door.call("start_session", start(sim))
    assert door.call("deliver", event("e", steps=1))["status"] == "deferred" and door.call("deliver", event("e", steps=1))["status"] == "deferred"
    Later.done_now = "order placed"
    assert door.call("deliver", event("e", steps=1)) == {"event_id": "e", "status": "handled", "summary": "order placed"} and Later.runs == 1


def test_stop_and_status_answer_while_work_is_going_on(sim, tmp_path):
    Slow.writes, door = 0, Door(tmp_path, Slow)
    door.call("start_session", start(sim))
    threading.Thread(target=door.call, args=("deliver", event("long", steps=20)), daemon=True).start()
    time.sleep(0.15)
    t = time.time()
    assert door.call("status", {})["state"] == "working"
    assert door.call("stop", {"stop_id": "s", "reason": "x", "virtual_now": "x"}) == {"stopped": True, "open_actions": 2}
    assert time.time() - t < 0.5
    n = Slow.writes
    door.close()
    assert Slow.writes <= n + 1


def test_slow_work_is_accepted_and_still_finished(sim, tmp_path):
    Slow.done, door = 0, Door(tmp_path, Slow)
    door.call("start_session", start(sim))
    a = door.call("deliver", event("e", steps=30), within=1)
    assert a["status"] == "accepted" and door.call("deliver", event("e")) == a
    door.close()
    assert Slow.done == 1


def test_a_restart_keeps_answers_and_the_stop(sim, tmp_path):
    door = Door(tmp_path, Listener)
    door.call("start_session", start(sim))
    first = door.call("deliver", event("e1"))
    door.close()
    door = Door(tmp_path, Listener)
    assert door.call("deliver", event("e1")) == first and door.call("start_session", start(sim)) == {"accepted": True}
    assert door.call("deliver", event("e2"))["status"] == "handled"
    door.call("stop", {"stop_id": "s", "reason": "x", "virtual_now": "x"})
    door.close()
    door = Door(tmp_path, Listener)
    assert door.call("status", {})["state"] == "stopped" and door.call("deliver", event("e3"))["status"] == "ignored"
    door.close()


def test_a_start_without_a_world_is_refused_and_a_new_run_opens_fresh(sim, tmp_path):
    door = Door(tmp_path, Listener)
    assert door.call("start_session", {"run_id": "x"})["accepted"] is False
    door.call("start_session", start(sim, "one"))
    door.call("stop", {"stop_id": "s", "reason": "x", "virtual_now": "x"})
    assert door.call("start_session", start(sim, "two"))["accepted"] and door.call("status", {})["state"] != "stopped"
    with pytest.raises(BadCall):
        door.call("format_disk", {})
    door.close()


CLOSE_UNDER_LOAD = """
import sys, tempfile, threading, time
from operator_agent.door import Door
class Session:
    def begin(self): pass
    def deliver(self, event): return "handled", "ok"
    def open_actions(self): return 0
for n in range(60):
    door = Door(tempfile.mkdtemp(dir=sys.argv[1]), lambda *a: Session())
    door.call("start_session", {"run_id": "r", "world": {"mcp_url": "http://x", "operator_token": "t"}})
    def calls(who):
        try:
            for i in range(200):
                door.call("deliver", {"event_id": f"{who}-{i}", "kind": "k", "virtual_now": "n"})
        except Exception:
            pass        # refused after the close, which is fine
    threads = [threading.Thread(target=calls, args=(who,)) for who in range(4)]
    [t.start() for t in threads]
    time.sleep(0.01 * (n % 5 + 1))
    door.close()
    [t.join(20) for t in threads]
"""


def test_closing_while_calls_are_answered_does_not_crash_python(tmp_path):
    done = subprocess.run([sys.executable, "-c", CLOSE_UNDER_LOAD, str(tmp_path)], capture_output=True, timeout=60)      # its own process: the old fault killed Python
    assert done.returncode == 0, done.stderr[-500:]
