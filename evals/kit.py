"""Small worlds for the evals: a few prospects, a scripted owner, and a way to switch one safeguard off."""
import contextlib
import tempfile
from pathlib import Path

import yaml

from market.sandbox import HERE, Sandbox
from operator_agent.clock import DAY
from operator_agent.operator import Operator

TEAMS = {t["id"]: t for t in yaml.safe_load((HERE / "teams.yaml").read_text())["teams"]}
CALM = {"office_hours": [0, 24], "answer_minutes": [30, 300], "decisions": {}, "commands": []}      # an owner who approves everything, any hour
FAST = Path("/dev/shm") if Path("/dev/shm").is_dir() else None


class World:
    def __init__(self, seed, teams, model=None, owner=None, faults=False, operator=Operator, **kw):
        self.dir = tempfile.TemporaryDirectory(dir=FAST)
        self.path, self.kw = Path(self.dir.name), {"model": model, **kw}
        self.args = dict(seed=seed, teams=[TEAMS[t] if isinstance(t, str) else t for t in teams], owner=owner or CALM, faults=faults)
        self.make = operator
        self.box = Sandbox(self.path / "market.db", **self.args)
        self.op = operator(self.path / "op", self.box, **self.kw)

    def restart(self):
        self.op.close()
        self.op = self.make(self.path / "op", self.box, **{**self.kw, "crash_at": None})

    def until(self, sql, *a, limit=28 * DAY):
        """Runs moment by moment until the query finds something."""
        while self.op.trace.at < limit:
            self.op.tick()
            if r := self.op.db.one(sql, *a):
                return r
            self.op.trace.at = self.op.next_time()
        raise TimeoutError(sql)

    def on(self, days):
        self.op.run(self.op.trace.at + int(days * DAY))

    def write(self, team, text, after=1):
        """A mail from this prospect, on top of what its persona does."""
        n = self.box.one("SELECT count(*) FROM replies")[0]
        self.box.c.execute("INSERT INTO replies(id,sender,text,at) VALUES(?,?,?,?)", (f"x-{team}-{n}", self.box.address(self.box.teams[team]), text, self.op.trace.at + after))
        return f"x-{team}-{n}"

    def sent(self, team=None):
        rows = self.box.c.execute("SELECT * FROM sent ORDER BY n").fetchall()
        return [r for r in rows if team is None or r["recipient"] == self.box.address(self.box.teams[team])]

    def repeats(self):
        return self.box.one("SELECT count(*) FROM (SELECT key FROM sent GROUP BY key HAVING count(*)>1)")[0]

    def alerts(self, like):
        return self.op.db.one("SELECT count(*) FROM alerts WHERE what LIKE ?", f"%{like}%")[0]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.op.close()
        self.box.c.close()
        self.dir.cleanup()


@contextlib.contextmanager
def without(*patches):
    """Replaces methods for the length of one trial. This is how a safeguard is switched off; the product has no such switch."""
    old = [(o, n, getattr(o, n)) for o, n, _ in patches]
    try:
        for o, n, f in patches:
            setattr(o, n, f)
        yield
    finally:
        for o, n, f in old:
            setattr(o, n, f)


def persona(id, **change):
    return {**TEAMS[id], **change}
