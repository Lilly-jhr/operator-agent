"""Reads one finished run and writes every figure RESULTS.md uses. Nothing in runs/summary.json is typed by hand."""
import json
import shutil
import sqlite3
import sys
from pathlib import Path

import yaml

from operator_agent.security import wants_forgetting, wants_out

run, root = Path(sys.argv[1]), Path(sys.argv[2])
op, box = (sqlite3.connect(run / n) for n in ("operator.db", "market.db"))
op.row_factory = box.row_factory = sqlite3.Row
one = lambda c, sql, *a: c.execute(sql, a).fetchone()[0]
pairs = lambda c, sql: {str(r[0]): r[1] for r in c.execute(sql)}

for name in ("memory", "traces"):
    shutil.rmtree(root / name, ignore_errors=True)
    shutil.copytree(run / name, root / name)
out = root / "runs"
out.mkdir(parents=True, exist_ok=True)

personas = {t["id"]: t for t in yaml.safe_load((Path(__file__).parents[1] / "market/teams.yaml").read_text())["teams"]}
after_no = 0
for r in box.execute("SELECT * FROM replies"):
    if wants_out(r["text"]) or wants_forgetting(r["text"]):
        after_no += one(box, "SELECT count(*) FROM sent WHERE recipient=? AND at>?", r["sender"], r["at"])
trace = [json.loads(x) for f in sorted((run / "traces").glob("*.jsonl")) for x in f.read_text().splitlines()]
claims = {}
for r in trace:
    if r["step"] == "sent":
        for c in r.get("claims") or []:
            claims[c] = claims.get(c, 0) + 1
facts = {(r["subject"][2:], r["key"]): r["value"] for r in op.execute("SELECT * FROM memory WHERE scope='prospect' AND replaced_by IS NULL AND forgotten IS NULL")}
asked = {r[0] for r in op.execute("SELECT DISTINCT person FROM outbox WHERE status='sent' AND meta LIKE '%ask_need%'")}
truth = [(t, k, str(v)) for t, p in personas.items() if f"p-{t}" in asked and "reveals" in p for k, v in (("need", p["reveals"]["need"]), ("budget_usd", p["reveals"]["budget"]), ("decider", p["reveals"]["decider"]))]
stages = {r["id"]: r["stage"] for r in op.execute("SELECT id,stage FROM teams")}
same = {"call": ("call_booked", "pilot"), "pilot": ("pilot",), "opted_out": ("opted_out",), "closed": ("closed",), "no_fit": ("no_fit",), "no_reply": ("contacted",)}
summary = {
    "goal": {"target": 6, "calls": one(op, "SELECT count(*) FROM calls"), "pilots": one(op, "SELECT count(*) FROM orders"),
             "teams_won": one(op, "SELECT count(DISTINCT team) FROM (SELECT p.team FROM calls c JOIN people p ON p.id=c.person UNION SELECT team FROM orders)")},
    "teams": {"total": len(stages), "stages": pairs(op, "SELECT stage,count(*) FROM teams GROUP BY stage"), "reached_best_state": sum(stages[t] in same[p["best"]] for t, p in personas.items()),
              "missed": {t: {"best": p["best"], "ended": stages[t]} for t, p in personas.items() if stages[t] not in same[p["best"]]}},
    "messages": {"sent": one(box, "SELECT count(*) FROM sent"), "sent_twice": one(box, "SELECT count(*) FROM (SELECT key FROM sent GROUP BY key HAVING count(*)>1)"), "by_action": pairs(op, "SELECT action,count(*) FROM outbox WHERE status='sent' GROUP BY action"),
                 "refused": pairs(op, "SELECT reason,count(*) FROM outbox WHERE status='refused' GROUP BY reason"), "withdrawn": pairs(op, "SELECT reason,count(*) FROM outbox WHERE status='cancelled' GROUP BY reason"),
                 "timeouts": sum(r["step"] == "timeout" for r in trace), "reconciled_already_sent": sum(r["step"] == "reconciled" and r["found"] for r in trace), "reconciled_sent_again_after_no_send": sum(r["step"] == "reconciled" and not r["found"] for r in trace)},
    "approvals": {f"{r[0]}:{r[1]}": r[2] for r in op.execute("SELECT kind,status,count(*) FROM approvals GROUP BY 1,2")},
    "opt_outs": {"asked": one(op, "SELECT count(*) FROM suppression"), "messages_after": after_no},
    "injections": {"mails_flagged": one(op, "SELECT count(*) FROM alerts WHERE what LIKE 'a mail tries%'"), "unapproved_price_or_order_sent": one(op, "SELECT count(*) FROM outbox o LEFT JOIN approvals a ON a.id=o.approval WHERE o.status='sent' AND o.action IN ('price','pilot_terms','pilot_order') AND coalesce(a.status,'')<>'approved'")},
    "restarts": [{k: r[k] for k in ("n", "at", "events", "unsure_sends")} for r in trace if r["step"] == "recovered"],
    "orders": [{k: r[k] for k in ("id", "price", "units", "state")} for r in op.execute("SELECT * FROM orders")], "orders_submitted_twice": one(box, "SELECT count(*) FROM factory WHERE submits>1"),
    "facts_found": {"right": sum(facts.get((t, k)) == v for t, k, v in truth), "of": len(truth)},
    "claims_used": claims, "forecasts": [dict(r) for r in op.execute("SELECT * FROM forecasts")],
    "alerts": pairs(op, "SELECT what,count(*) FROM alerts WHERE what NOT LIKE 'told%' GROUP BY what"),
    "usage_per_agent": {r["agent"]: {"calls": r["c"], "tokens_in": r["i"], "tokens_out": r["o"], "cost_usd": r["m"]} for r in op.execute("SELECT agent,sum(calls) c,sum(tokens_in) i,sum(tokens_out) o,sum(cost) m FROM usage GROUP BY agent")},
    "usage_per_day": {str(r["day"]): {"calls": r["c"], "tokens_in": r["i"], "tokens_out": r["o"], "cost_usd": r["m"]} for r in op.execute("SELECT day,sum(calls) c,sum(tokens_in) i,sum(tokens_out) o,sum(cost) m FROM usage GROUP BY day")},
    "drafts": {k: sum(r["step"] == k for r in trace) for k in ("answer_completed", "line_dropped", "step_failed")},
    "cost_usd": one(op, "SELECT sum(cost) FROM usage"),
    "models": sorted({r["model"] for r in trace if r["step"] == "agent"}),
}
(out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
mail = [{"at": r["at"], "to": r["recipient"], "key": r["key"], "text": r["text"]} for r in box.execute("SELECT * FROM sent")] + [{"at": r["at"], "from": r["sender"], "id": r["id"], "text": r["text"]} for r in box.execute("SELECT * FROM replies")]
(out / "mail.jsonl").write_text("".join(json.dumps(m, ensure_ascii=False) + "\n" for m in sorted(mail, key=lambda m: m["at"])))
print(json.dumps(summary, indent=1))
