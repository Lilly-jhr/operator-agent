"""Records two small runs with the scripted model, free and in seconds. Usage: python scripts/small_runs.py [out]

runs/second-product/   one prospect for each registered product, served by the same registered agents
runs/short-history/    history squeezed from 800 to 25 tokens, with the exact prompt each agent was given
"""
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]
from evals.kit import World, persona  # noqa: E402
from operator_agent.models import ScriptedModel  # noqa: E402

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "runs"


class Listening(ScriptedModel):
    """The scripted model, keeping every prompt it is given."""

    def __init__(self):
        self.heard = []

    def ask(self, agent, system, prompt, data):
        self.heard.append({"agent": agent["id"], "instructions": system, "prompt": prompt})
        return super().ask(agent, system, prompt, data)


def rows(w):
    return [json.loads(x) for f in sorted((w.path / "op/traces").glob("*.jsonl")) for x in f.read_text().splitlines()]


def keep(w, name, result):
    shutil.rmtree(OUT / name, ignore_errors=True)
    shutil.copytree(w.path / "op/traces", OUT / name / "traces")
    (OUT / name / "result.json").write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n")


def second_product():
    with World(1, ["mesob", persona("gondar")]) as w:
        w.on(28)
        trace, by = rows(w), {}
        for team in ("mesob", "gondar"):
            mine = [r for r in trace if re.search(rf"[:-]{team}\b", str(r.get("thread")))]
            by[team] = {"product": w.op.db.one("SELECT product FROM teams WHERE id=?", team)[0], "stage": w.op.db.one("SELECT stage FROM teams WHERE id=?", team)[0],
                        "agents": {f"{a} v{v}": sum(r["step"] == "agent" and (r["agent"], r["agent_version"]) == (a, v) for r in mine) for a, v in sorted({(r["agent"], r["agent_version"]) for r in mine if r["step"] == "agent"})},
                        "actions_sent": [r["action"] for r in mine if r["step"] == "sent"],
                        "order": [dict(r) for r in w.op.db.all("SELECT o.id,o.product,o.price,o.units,o.state FROM orders o WHERE o.team=?", team)],
                        "messages": [{"to_them": r["text"]} for r in w.sent(team)]}
        keep(w, "second-product", by)
        return by


def short_history():
    model = Listening()
    with World(1, ["ambo"], model=model) as w:
        doc = w.op.reg.get("agent", "conversation")
        w.op.reg.update("agent", "conversation", {"context": [{**c, "max_tokens": 25} if c["source"] == "history" else c for c in doc["context"]]}, "dawit", "to show what is left out")
        w.until("SELECT 1 FROM promises WHERE status='kept'")
        w.on(6)
        calls = [r for r in rows(w) if r["step"] == "agent"]
        assert [c["agent"] for c in calls] == [h["agent"] for h in model.heard]
        inputs = {}
        for c, h in zip(calls, model.heard):
            cut = sum(x["left_out"] for x in c["context"])
            if h["agent"] not in inputs or cut > inputs[h["agent"]]["lines_left_out"]:
                inputs[h["agent"]] = {"trace_row": c["n"], "lines_left_out": cut, "context": c["context"], **h}
        result = {"history_budget": {"registered": next(c["max_tokens"] for c in doc["context"] if c["source"] == "history"), "in_this_run": 25},
                  "left_out": {s: sum(x["left_out"] for c in calls for x in c["context"] if x["source"] == s) for s in sorted({x["source"] for c in calls for x in c["context"]})},
                  "promises": [dict(r) for r in w.op.db.all("SELECT * FROM promises")], "inputs": inputs}
        keep(w, "short-history", result)
        return result


if __name__ == "__main__":
    print(json.dumps(second_product(), indent=1, ensure_ascii=False)[:3500])
    r = short_history()
    print({k: v for k, v in r.items() if k != "inputs"}, {k: v["lines_left_out"] for k, v in r["inputs"].items()})
    print(r["inputs"]["conversation"]["prompt"][-1800:])
