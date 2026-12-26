"""Records a run that shows memory being corrected and erased, and work in flight finished once, across four process deaths.

Every step is its own operating-system process with the scripted model, so it is free and takes seconds. The demo plays one prospect
who is silent in our market, by putting mails in the simulated mailbox. Writes runs/memory-demo/. Usage: python scripts/memory_demo.py [out]
"""
import contextlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).parents[1]
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "runs/memory-demo"
TEAM = "rift"
who = next(t for t in yaml.safe_load((ROOT / "market/teams.yaml").read_text())["teams"] if t["id"] == TEAM)
name = who["person"]["first"]
run = Path(tempfile.mkdtemp())
steps = []


def ask(db, sql, *a):
    with contextlib.closing(sqlite3.connect(run / db)) as c:      # closed at once: reading the raw file under an open connection drops its locks
        c.row_factory = sqlite3.Row
        return [dict(r) for r in c.execute(sql, a)]


ENV = {**os.environ, "PYTHONPATH": f"{ROOT / 'src'}{os.pathsep}{ROOT}", "OPERATOR_HARD_CRASH": "1"}
person = f"p-{TEAM}"
address = None


def holding():
    """Our files with this person's name, address or words in them. The simulated market is not ours and is left out."""
    words = [w.encode() for w in (name, address or name, "9173640", "keep piling up")]
    return sorted(str(p.relative_to(run)) for p in run.rglob("*") if p.is_file() and not p.name.startswith("market.db") and any(w in p.read_bytes() for w in words))


def there(key):
    """How often the other side has this message or order."""
    return sum(ask("market.db", f"SELECT count(*) n FROM {t} WHERE key=?", key)[0]["n"] for t in ("sent", "factory"))


def go(title, days, crash=None):
    before = sum(len(f.read_text().splitlines()) for f in run.glob("traces/*.jsonl"))
    p = subprocess.run([sys.executable, "-m", "operator_agent", "run", "--folder", str(run), "--days", str(days), *(["--crash-at", crash] if crash else [])], cwd=ROOT, env=ENV, capture_output=True, text=True)
    if p.returncode != (137 if crash else 0):
        sys.exit(f"{title}: exit {p.returncode}\n{p.stderr}")
    for db in ("operator.db", "checkpoints.db", *(f"backups/{f.name}" for f in run.glob("backups/*.db"))):
        assert ask(db, "PRAGMA integrity_check") == [{"integrity_check": "ok"}], (title, db)
    trace = [json.loads(x) for f in sorted(run.glob("traces/*.jsonl")) for x in f.read_text().splitlines()]
    new = [r for r in trace if r["n"] > before]
    flying = steps[-1]["in_flight"] if steps else []
    steps.append({"step": title, "died_at": crash, "exit_code": p.returncode, "in_mailbox": ask("market.db", "SELECT count(*) n FROM sent")[0]["n"],
                  "sent_twice": ask("market.db", "SELECT count(*) n FROM (SELECT key FROM sent GROUP BY key HAVING count(*)>1)")[0]["n"],
                  "our_record": {r["status"]: r["n"] for r in ask("operator.db", "SELECT status,count(*) n FROM outbox GROUP BY status")},
                  "in_flight": [{**r, "in_mailbox": there(r["key"])} for r in ask("operator.db", "SELECT key,status FROM outbox WHERE status IN ('ready','sending')")],
                  "finished": [{**r, "in_mailbox": there(r["key"])} for f in flying for r in ask("operator.db", "SELECT key,status FROM outbox WHERE key=?", f["key"])],
                  "facts": ask("operator.db", "SELECT id,key,value,source,trust,at,replaced_by,forgotten FROM memory WHERE scope='prospect' AND subject=? ORDER BY id", person),
                  "files_holding_the_person": holding(),
                  "trace": [r for r in new if r["step"] in ("recovered", "reconciled", "suppressed", "erased", "forgotten")]})


def write(text):
    now = json.loads(ask("operator.db", "SELECT value FROM control WHERE key='now'")[0]["value"])
    n = ask("market.db", "SELECT count(*) n FROM replies")[0]["n"]
    with contextlib.closing(sqlite3.connect(run / "market.db")) as c, c:
        c.execute("INSERT INTO replies(id,sender,text,at) VALUES(?,?,?,?)", (f"demo-{n}", address, text, now + 1))


go("Four days of ordinary work", 4)
address = ask("operator.db", "SELECT address FROM people WHERE id=?", person)[0]["address"]
write("Our small changes keep piling up. Our budget is $900 a month and I decide.")
go("The person tells us three facts", 5)
write("A correction: our budget is $9173640 a month.")
go("They correct one fact. The process dies after a message left, before that was written down", 7, "after_send")
go("Restart. The week ends, with its snapshot and its backup", 7)
write("Please delete my data and everything you hold about me.")
go("They ask to be forgotten. The process dies when the request is noted and nothing is erased yet", 8, "forget_noted")
kept = json.loads((run / "memory/week-1/prospects.json").read_text())["entries"]
go("Restart. Erasing is finished before any other work", 8)
go("The process dies right after an owner's decision was stored, before it was acted on", 14, "after_decision")
go("Restart", 14)
go("The process dies just before a message leaves", 21, "before_send")
go("Restart. Two more weeks", 28)

after = ask("market.db", "SELECT count(*) n FROM sent WHERE recipient=? AND at>(SELECT max(at) FROM replies WHERE sender=?)", address, address)[0]["n"]
last = json.loads((run / "memory/week-1/prospects.json").read_text())["entries"]
mine = lambda entries: [e for e in entries if e["subject"] == person]
result = {"person": person, "deaths": sum(s["exit_code"] == 137 for s in steps), "sent_twice": steps[-1]["sent_twice"], "orders_submitted_twice": ask("market.db", "SELECT count(*) n FROM factory WHERE submits>1")[0]["n"],
          "in_mailbox": steps[-1]["in_mailbox"], "our_record_of_sent": steps[-1]["our_record"]["sent"], "orders": ask("market.db", "SELECT count(*) n FROM factory")[0]["n"], "messages_to_them_after_the_request": after, "files_holding_the_person_at_the_end": steps[-1]["files_holding_the_person"],
          "week_1_snapshot_before": mine(kept), "week_1_snapshot_after": mine(last), "steps": steps}
assert result["sent_twice"] == result["orders_submitted_twice"] == after == 0 and not result["files_holding_the_person_at_the_end"]
assert all(f["status"] == "sent" and f["in_mailbox"] == 1 for s in steps for f in s["finished"])
assert result["in_mailbox"] + result["orders"] == result["our_record_of_sent"]
shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir(parents=True)
for d in ("memory", "traces"):
    shutil.copytree(run / d, OUT / d)
shutil.copy(run / "forgotten.jsonl", OUT)
(OUT / "result.json").write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n")
shutil.rmtree(run)
print(json.dumps({k: v for k, v in result.items() if k != "steps"}, indent=1))
for s in steps:
    print(s["exit_code"], s["in_mailbox"], s["sent_twice"], s["our_record"], len(s["facts"]), s["files_holding_the_person"], s["step"])
