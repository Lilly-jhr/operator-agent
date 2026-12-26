"""Front door: Operator contract v1 (operator@1.0.0). Five tools, whatever carries the calls.

- Every answer is stored under its key (run_id, event_id, stop_id) before it is given, so a repeat gets the first answer.
- Work happens on one thread, in order. describe, status and stop never wait for it.
- After a stop nothing is written to the world again, also not after a restart of this process.
"""
import json
import os
import sqlite3
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from .security import digest

IDLE = 3        # seconds between looks at unfinished work
WAIT = 50       # seconds a delivery may take before we answer "accepted" and go on working
SECRET = ("token", "secret", "authorization", "key", "password")


def expired(start):
    try:
        return datetime.fromisoformat(start["world"]["expires_at"].replace("Z", "+00:00")).timestamp() < time.time()
    except (KeyError, AttributeError, ValueError):
        return False


def redact(v, name=""):
    if isinstance(v, dict):
        return {k: redact(x, k) for k, x in v.items()}
    if isinstance(v, list):
        return [redact(x) for x in v]
    return "***" if isinstance(v, str) and any(s in name.lower() for s in SECRET) else v


class BadCall(ValueError):
    code = "invalid_arguments"


class Door:
    def __init__(self, folder, session, name="operator-agent", version="1.0.0", models=(), products=(), repo_url=None):
        """session(folder, start, stopped) builds the object that does the work: begin(), deliver(event), open_actions()."""
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        path = self.folder / "door.db"
        self.db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        os.chmod(path, 0o600)       # holds the run's token, so that a restart can go on with the run
        self.db.executescript("PRAGMA journal_mode=WAL; PRAGMA synchronous=FULL;"
                              "CREATE TABLE IF NOT EXISTS answers(tool TEXT, key TEXT, answer TEXT, PRIMARY KEY(tool,key));"
                              "CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, start TEXT, stopped INT DEFAULT 0, n INTEGER);"
                              "CREATE TABLE IF NOT EXISTS unanswered(id TEXT PRIMARY KEY, item TEXT, got REAL);")
        self.lock, self.going = threading.RLock(), {}
        self.make, self.session, self.stopped = session, None, threading.Event()
        self.worker = ThreadPoolExecutor(1, "work")
        self.busy, self.closed = 0, threading.Event()
        self.about = {"contract": "operator", "contract_version": "1", "name": name, "version": version}
        if models:
            self.about["models"] = list(models)
        if products:
            self.about["products"] = list(products)
        if repo_url:
            self.about["repo_url"] = repo_url
        self.restarting = False
        r = self.db.execute("SELECT id,start,stopped FROM runs ORDER BY n DESC LIMIT 1").fetchone()
        if r and not expired(json.loads(r[1])):
            self.restarting = True
            self._open(json.loads(r[1]), bool(r[2]))
        threading.Thread(target=self._between_events, daemon=True).start()

    def call(self, tool, args, within=WAIT):
        """One contract call. Raises BadCall for a call that does not fit the contract."""
        if tool not in ("describe", "start_session", "deliver", "status", "stop"):
            raise BadCall(f"no tool '{tool}'")
        started = time.time()
        answer = getattr(self, "_" + tool)(args or {}, within)
        if tool not in ("describe", "status"):
            self._log(tool, args, answer, started)
        return answer

    # ---- calls whose answer has not left yet, so that a restart can still give it ----

    def owe(self, id, item):
        with self.lock:
            self.db.execute("INSERT OR IGNORE INTO unanswered VALUES(?,?,?)", (id, json.dumps(item), time.time()))

    def paid(self, id):
        with self.lock:
            self.db.execute("DELETE FROM unanswered WHERE id=?", (id,))

    def owed(self, within=55):
        with self.lock:
            self.db.execute("DELETE FROM unanswered WHERE got<?", (time.time() - within,))
            return [json.loads(r[0]) for r in self.db.execute("SELECT item FROM unanswered ORDER BY got").fetchall()]

    # ---- the five tools ----

    def _describe(self, args, within):
        return self.about

    def _status(self, args, within):
        return {"state": "stopped" if self.stopped.is_set() else "restarting" if self.restarting else "working" if self.busy else "idle", "in_flight": []}

    def _start_session(self, a, within):
        run = self._need(a, "run_id")

        def first():
            world = a.get("world") or {}
            if not world.get("mcp_url") or not world.get("operator_token"):
                return {"accepted": False, "message": "world.mcp_url and world.operator_token are needed"}
            with self.lock:
                n = self.db.execute("SELECT coalesce(max(n),0)+1 FROM runs").fetchone()[0]
                self.db.execute("INSERT INTO runs(id,start,n) VALUES(?,?,?)", (run, json.dumps(a), n))
            opening = self._open(a, False)
            try:        # rules only the owner's people know should be on file before the first prospect writes
                opening.result(timeout=max(1, within - 2))
            except Exception:  # noqa: BLE001  still opening, or already logged: the run can start either way
                pass
            return {"accepted": True}
        return self._once("start_session", run, first)

    def _deliver(self, a, within):
        event = self._need(a, "event_id")
        self._need(a, "kind")
        self._need(a, "virtual_now")

        def first():
            if self.stopped.is_set():
                return {"event_id": event, "status": "ignored", "summary": "stopped by the owner"}
            if not self.session:
                return {"event_id": event, "status": "ignored", "summary": "no session is open"}
            job = self._submit(self.session.deliver, a)
            try:
                status, summary = job.result(timeout=max(1, within))
            except TimeoutError:
                return {"event_id": event, "status": "accepted", "summary": "still working on it"}
            except Exception as e:  # noqa: BLE001  a fault in one event must not close the door
                self._log("fault", {"event_id": event}, {"error": f"{type(e).__name__}: {e}"}, time.time())
                return {"event_id": event, "status": "deferred", "summary": "could not be handled now; kept for the next event"}
            return {"event_id": event, "status": status, "summary": summary[:2000]}
        with self.lock:
            r = self.db.execute("SELECT answer FROM answers WHERE tool='deliver' AND key=?", (event,)).fetchone()
        if r and json.loads(r[0])["status"] in ("deferred", "accepted") and hasattr(self.session, "finished") and (said := self.session.finished(event)):
            # Sent again because we answered "not yet". The work is done by now, so the repeat hears that instead of the old answer.
            with self.lock:
                self.db.execute("UPDATE answers SET answer=? WHERE tool='deliver' AND key=?", (json.dumps({"event_id": event, "status": "handled", "summary": said[:2000]}), event))
        return self._once("deliver", event, first)

    def _stop(self, a, within):
        def first():
            self.stopped.set()          # read before every write to the world
            with self.lock:
                self.db.execute("UPDATE runs SET stopped=1 WHERE n=(SELECT max(n) FROM runs)")
            return {"stopped": True, "open_actions": self.session.open_actions() if self.session else 0}
        return self._once("stop", self._need(a, "stop_id"), first)

    # ---- inside ----

    @staticmethod
    def _need(a, name):
        if not isinstance(a.get(name), str) or not a[name]:
            raise BadCall(f"'{name}' is missing")
        return a[name]

    def _once(self, tool, key, first):
        """The first call does the work. A repeat gets the stored answer, or waits for the one being made."""
        with self.lock:
            if r := self.db.execute("SELECT answer FROM answers WHERE tool=? AND key=?", (tool, key)).fetchone():
                return json.loads(r[0])
            mine = (tool, key) not in self.going
            job = self.going.setdefault((tool, key), Future())
        if not mine:
            return job.result(timeout=WAIT + 10)
        try:
            answer = first()
            with self.lock:
                self.db.execute("INSERT OR IGNORE INTO answers VALUES(?,?,?)", (tool, key, json.dumps(answer)))
            job.set_result(answer)
            return answer
        except BaseException as e:
            job.set_exception(e)
            raise
        finally:
            with self.lock:
                self.going.pop((tool, key), None)

    def _open(self, start, stopped):
        self.stopped = threading.Event()
        if stopped:
            self.stopped.set()
        self.session = self.make(self.folder / digest(start["run_id"])[:12], start, self.stopped)

        def begin():
            try:
                if not stopped:
                    self.session.begin()
            finally:
                self.restarting = False
        job = self._submit(begin)
        job.add_done_callback(self._fault("begin"))
        return job

    def _fault(self, where):
        return lambda f: f.exception() and self._log("fault", {"at": where}, {"error": f"{type(f.exception()).__name__}: {f.exception()}"}, time.time())

    def _between_events(self):
        """While no event is being handled, the session may finish what an outage or a missing approval held up."""
        while not self.closed.wait(IDLE):
            if not self.busy and not self.restarting and not self.stopped.is_set() and hasattr(self.session, "idle"):
                self._submit(self.session.idle).add_done_callback(self._fault("idle"))

    def _submit(self, f, *a):
        def run():
            try:
                return f(*a)
            finally:
                with self.lock:
                    self.busy -= 1
        with self.lock:
            self.busy += 1
        return self.worker.submit(run)

    def _log(self, tool, args, answer, started):
        """Everything Sim Hours sends, without its secrets. This is how we learn shapes the contract leaves open."""
        with self.lock, open(self.folder / "door.jsonl", "a") as f:
            f.write(json.dumps({"at": round(time.time(), 2), "took_s": round(time.time() - started, 2), "tool": tool, "args": redact(args), "answer": answer}, ensure_ascii=False) + "\n")

    def close(self):
        self.closed.set()
        self.worker.shutdown(wait=True)
        with self.lock:             # a call may still be storing its answer; closing under it would crash Python itself
            self.db.close()


class Listener:
    """Takes part without acting: reads the world's tool list and records every event. For the first look at a market we have not seen."""

    def __init__(self, folder, start, stopped, client=None):
        from .mcp import McpClient
        self.folder, self.start, self.stopped = Path(folder), start, stopped
        self.folder.mkdir(parents=True, exist_ok=True)
        self.world = client or McpClient(start["world"]["mcp_url"], start["world"]["operator_token"], timeout=20, tries=2)

    def begin(self):
        (self.folder / "start.json").write_text(json.dumps(redact(self.start), indent=1, ensure_ascii=False))
        tools = self.world.tools()
        (self.folder / "world_tools.json").write_text(json.dumps(tools, indent=1, ensure_ascii=False))

    def deliver(self, event):
        with open(self.folder / "events.jsonl", "a") as f:
            f.write(json.dumps(redact(event), ensure_ascii=False) + "\n")
        return "handled", f"recorded {event['kind']}; listening only"

    def open_actions(self):
        return 0
