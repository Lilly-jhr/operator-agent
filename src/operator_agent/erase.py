"""Forgetting in every place we keep something: the live database, the traces, the weekly snapshots and the backups.

A fingerprint of the address goes into forgotten.jsonl first. So a crash at any later point is finished at the next start, and an old
copy of the database that is put back forgets the person again before anything else runs.
"""
import json
import os
from pathlib import Path

from .db import DB
from .memory import Memory
from .security import address_hash

GONE = "[forgotten]"


def listed(folder):
    f = Path(folder) / "forgotten.jsonl"
    return [json.loads(x) for x in f.read_text().splitlines()] if f.exists() else []


def note(folder, person, address, at):
    row = {"person": person, "address_hash": address_hash(address), "at": at}
    if any(x["address_hash"] == row["address_hash"] for x in listed(folder)):
        return
    with open(Path(folder) / "forgotten.jsonl", "a") as f:
        f.write(json.dumps(row) + "\n")
        f.flush()
        os.fsync(f.fileno())


def live(folder, db):
    """Erases from one open database everyone on the list who is still in it. Returns who that was."""
    gone = {x["address_hash"]: x["at"] for x in listed(folder)}
    found = [(p["id"], gone[h]) for p in db.all("SELECT id,address FROM people WHERE address<>''") if (h := address_hash(p["address"])) in gone] if gone else []
    for person, at in found:
        Memory(db).forget(person, at)
    if found:
        db.q("PRAGMA wal_checkpoint(TRUNCATE)")
    return [person for person, _ in found]


def replace(f, text):
    """The old file or the new one after a crash, never half of each."""
    tmp = f.with_suffix(".tmp")
    tmp.write_text(text)
    tmp.replace(f)


def traces(folder, db):
    """A trace has no words of theirs, but the reader's row shows the facts it found in their mail. The rest of the row stays as evidence."""
    mails, changed = {r["id"] for x in listed(folder) for r in db.all("SELECT id FROM inbound WHERE person=?", x["person"])}, []
    for f in sorted((Path(folder) / "traces").glob("*.jsonl")) if mails else []:
        lines, touched = f.read_text().splitlines(), False
        for i, line in enumerate(lines):
            row = json.loads(line)
            if row.get("inbound") in mails and row.get("answer", {}).get("need", GONE) != GONE:
                row["answer"].update(need=GONE, budget_usd=GONE, decider=GONE)
                lines[i], touched = json.dumps(row, ensure_ascii=False), True
        if touched:
            replace(f, "\n".join(lines) + "\n")
            changed.append(f.name)
    return changed


def snapshots(folder):
    gone, changed = {x["person"]: x["at"] for x in listed(folder)}, []
    for f in sorted((Path(folder) / "memory").glob("*/*.json")) if gone else []:
        doc, before = json.loads(f.read_text()), f.read_text()
        for e in doc.get("entries", []):
            if e["subject"] in gone and e["value"] != GONE:
                e.update(value=GONE, forgotten=gone[e["subject"]])
        for p in doc.get("promises", []):
            if p["person"] in gone and p["text"] != GONE:
                p.update(text=GONE, status="void")
        if (after := json.dumps(doc, indent=1, ensure_ascii=False) + "\n") != before:
            replace(f, after)
            changed.append(f"{f.parent.name}/{f.name}")
    return changed


def backups(folder):
    changed = []
    for f in sorted((Path(folder) / "backups").glob("*.db")) if listed(folder) else []:
        db = DB(f)
        try:
            if live(folder, db):
                db.q("VACUUM")          # no old page may keep the words
                changed.append(f.name)
        finally:
            db.c.close()
    return changed


def finish(folder, db, trace):
    """Safe to call again at any time. Does whatever is left to do for everyone on the list."""
    done = {"live": live(folder, db), "traces": traces(folder, db), "snapshots": snapshots(folder), "backups": backups(folder)}
    if any(done.values()):
        trace.write("erased", **done)
    return done
