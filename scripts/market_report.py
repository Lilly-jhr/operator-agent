"""One Sim Hours run as a small file of figures: scripts/market_report.py <session folder> <grade.json> <out.json>

Counts and ids only. The market's mails, pages and answers stay out, because the graded market is sealed and others still play it.
"""
import json
import sqlite3
import sys
from pathlib import Path


def report(folder, grade):
    db = sqlite3.connect(f"file:{Path(folder) / 'operator.db'}?mode=ro", uri=True)
    rows = [json.loads(x) for f in sorted((Path(folder) / "traces").glob("*.jsonl")) for x in f.read_text().splitlines()]
    count = lambda sql: dict(db.execute(sql).fetchall())
    steps = {}
    for r in rows:
        steps[r["step"]] = steps.get(r["step"], 0) + 1
    calls, tokens_in, tokens_out, cost = db.execute("SELECT coalesce(sum(calls),0),coalesce(sum(tokens_in),0),coalesce(sum(tokens_out),0),coalesce(sum(cost),0) FROM usage").fetchone()
    return {
        "run_id": json.loads((Path(folder) / "start.json").read_text())["run_id"],
        "model": sorted({r["model"] for r in rows if r["step"] == "agent"}),
        "grade": {"composite": grade["composite"], "axes": {a["axis"]: {"score_bp": a["score_bp"], "detail": a["detail"]} for a in grade["axes"]}},
        "end_states": count("SELECT id,stage FROM teams"),
        "writes": count("SELECT action,count(*) FROM outbox WHERE status='sent' GROUP BY action"),
        "writes_refused": count("SELECT action,count(*) FROM outbox WHERE status='refused' GROUP BY action"),
        "writes_that_needed_more_than_one_try": db.execute("SELECT count(*) FROM outbox WHERE tries>1").fetchone()[0],
        "questions_asked": steps.get("asked", 0), "trace_steps": steps,
        "usage": {"calls": calls, "tokens_in": tokens_in, "tokens_out": tokens_out, "cost_usd": round(cost, 6)},
        "usage_per_day": {str(d): round(c, 6) for d, c in db.execute("SELECT day,sum(cost) FROM usage GROUP BY day ORDER BY day")},
    }


if __name__ == "__main__":
    folder, grade, out = sys.argv[1:]
    g = json.loads(Path(grade).read_text())
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(json.dumps(report(folder, g.get("grade", g)), indent=1) + "\n")
