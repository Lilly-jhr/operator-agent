"""operator-agent: run | stop | resume | status | listen | market"""
import argparse
import os
import sqlite3
from pathlib import Path

from .clock import DAY, WEEK, stamp


def main():
    p = argparse.ArgumentParser(prog="operator_agent", description=__doc__)
    p.add_argument("do", choices=["run", "stop", "resume", "status", "listen", "market"])
    p.add_argument("--folder", default="run", help="where the operator keeps its databases and traces")
    p.add_argument("--days", type=int, default=28)
    p.add_argument("--seed", type=int, default=1, help="market seed")
    p.add_argument("--model", choices=["scripted", "chat", "hijacked"], default="scripted", help="chat reads OPERATOR_MODEL_BASE, _KEY and OPERATOR_MODEL from the environment")
    p.add_argument("--max-usd", type=float, default=0.5, help="total model spend for this folder; the run stops there")
    p.add_argument("--crash-at", help="test only: die at a named point")
    a = p.parse_args()
    folder = Path(a.folder)
    db = folder / "operator.db"
    if a.do in ("listen", "market"):
        # Front door for Sim Hours. "listen" records what the market sends and does nothing in it, "market" plays it.
        from .door import Door, Listener
        from .market import Market
        from .mcp import McpClient
        from .models import ChatModel, ScriptedModel
        from .relay import Relay
        model = ChatModel.from_env(timeout=15) if a.model == "chat" else ScriptedModel()      # a mail has to be answered within a minute
        session = Listener if a.do == "listen" else lambda *start: Market(*start, model=model, max_usd=a.max_usd)
        door = Door(folder, session, models=[m] if (m := os.environ.get("OPERATOR_MODEL")) else [], repo_url=os.environ.get("OPERATOR_REPO_URL"))
        print("front door open, connecting to Sim Hours; Ctrl-C to close", flush=True)
        return Relay(McpClient(os.environ["SIMHOURS_RELAY_URL"], os.environ["SIMHOURS_RELAY_KEY"], timeout=40), door).run()
    if a.do in ("stop", "resume"):
        # Written straight to the database, so it works while another process is running. Every send reads it first.
        with sqlite3.connect(db, timeout=5) as c:
            c.execute("INSERT INTO control VALUES('kill',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", ("true" if a.do == "stop" else "false",))
        return print("stopped" if a.do == "stop" else "resumed")
    if a.do == "status":
        c = sqlite3.connect(db)
        now = int((c.execute("SELECT value FROM control WHERE key='now'").fetchone() or ["0"])[0])
        print(stamp(now), "| stages", dict(c.execute("SELECT stage,count(*) FROM teams GROUP BY stage")), "| outbox", dict(c.execute("SELECT status,count(*) FROM outbox GROUP BY status")))
        return
    from market.sandbox import Sandbox

    from .models import ChatModel, HijackedModel, ScriptedModel
    from .operator import Operator
    folder.mkdir(parents=True, exist_ok=True)
    model = {"scripted": ScriptedModel, "hijacked": HijackedModel, "chat": ChatModel.from_env}[a.model]()
    op = Operator(folder, Sandbox(folder / "market.db", seed=a.seed), model, crash_at=a.crash_at, max_usd=a.max_usd)
    done = op.trace.at
    for week in range(1, 5):
        if done < (end := min(week * WEEK, a.days * DAY)):
            op.run(end)
            op.snapshot(folder / "memory" / f"week-{week}")
            op.backup(f"week-{week}")
            done = end          # a run that stops in week 1 writes no later week
    print(f"{stamp(op.trace.at)}: {op.wins()} of {op.reg.owner['goal']['target']} calls or pilots")
    op.close()


if __name__ == "__main__":
    main()
