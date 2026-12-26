"""The operator: takes in mail and decisions, runs due events through the graph, and recovers after a crash."""
import contextlib
import fcntl
import json
import sqlite3
import traceback
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

from . import context, erase, graph
from .clock import DAY, WEEK, at_time, stamp
from .db import DB
from .gateway import Gateway
from .memory import Memory
from .models import ModelError, ScriptedModel, SpendLimit
from .registry import Registry
from .security import signals, wants_forgetting, wants_out
from .trace import Trace

GUESS = {"reply": (3, 10), "win": (2, 6)}      # starting guess for the forecast, as if we had already seen 3 replies in 10 and 2 wins in 6
STALE_ORDER_DAYS = 4
ENOUGH = 8        # finished sequences needed before a signal may change who is contacted first


class Deferred(Exception):
    """Today's spending limit is reached. The work waits for tomorrow."""


class Operator:
    def __init__(self, folder, sandbox, model=None, crash_at=None, registry_root=None, max_usd=None):
        self.folder, self.max_usd = Path(folder), max_usd
        self.folder.mkdir(parents=True, exist_ok=True)
        self.lock = open(self.folder / "lock", "w")
        fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)      # a second worker on the same data fails here
        self.db = DB(self.folder / "operator.db")
        self.reg = Registry(self.db)
        self.reg.load(*([registry_root] if registry_root else []))
        self.memory, self.trace = Memory(self.db), Trace(self.folder / "traces")
        self.box, self.model = sandbox, model or ScriptedModel()
        sandbox.clock = lambda: self.trace.at
        self.gateway = Gateway(self.db, self.reg, self.memory, self.trace, sandbox.mail, sandbox.factory, sandbox.desk, crash_at)
        self.checkpoints = sqlite3.connect(self.folder / "checkpoints.db", check_same_thread=False)
        self.saver = SqliteSaver(self.checkpoints)
        self.graph = graph.build(self, self.saver)
        self.trace.at = self.db.get("now", 0)
        erase.finish(self.folder, self.db, self.trace)      # before anything else: a crash or an old copy may have left something
        self.look_first()
        self.recover()

    def close(self):
        self.db.c.close()
        self.checkpoints.close()
        self.lock.close()

    # ---- the loop ----

    def run(self, until):
        while True:
            self.tick()
            nxt = self.next_time()
            if nxt is None or nxt > until:
                break
            self.trace.at = nxt
        self.trace.at = until
        self.db.put("now", until)

    def next_time(self):
        now = self.trace.at
        beat = at_time(now // DAY, 8)
        times = [beat if beat > now else beat + DAY, self.box.next_after(now)]
        r = self.db.one("SELECT min(due) FROM events WHERE status='new' AND due>?", now)
        times.append(r[0])
        return min(t for t in times if t is not None)

    def tick(self):
        """One moment of work. While the kill switch is on nothing here runs except listening for the owner's release."""
        now = self.trace.at
        self.db.put("now", now)
        self.trace.trigger = self.trace.thread = None
        for c in self.box.desk.commands(now):
            self.owner_command(c)
        if self.db.get("kill"):
            return
        self.take_mail()
        self.take_teams()
        for d in self.box.desk.decisions(self.db.get("desk_read", -1), now):
            self.trace.trigger = f"decision:{d['id']}"
            self.gateway.decide(d, "approvals")
        self.db.put("desk_read", now)       # moved only after all are recorded; a repeat after a crash changes nothing
        self.heartbeat()
        self.settle()
        while not self.db.get("kill") and (e := self.db.one("SELECT * FROM events WHERE status='new' AND due<=? ORDER BY due,id", now)):
            self.handle(e)
        self.gateway.notify_owner()

    def handle(self, e):
        self.trace.trigger, self.trace.thread = e["kind"], e["id"]
        if e["kind"] == "outbox.retry":          # only there to wake the loop; settle() does the work
            self.db.q("UPDATE events SET status='done' WHERE id=?", e["id"])
            return self.settle()
        self.db.q("UPDATE events SET status='running' WHERE id=?", e["id"])
        config = {"configurable": {"thread_id": e["id"]}}
        state = self.graph.get_state(config)
        try:
            # A thread with saved work resumes after its last finished step. A fresh one starts from its event.
            self.graph.invoke(None if state.next else {"event": e["id"], "kind": e["kind"]}, config, durability="sync")
            self.db.q("UPDATE events SET status='done' WHERE id=?", e["id"])
        except Deferred as x:
            self.db.q("UPDATE events SET status='new', due=? WHERE id=?", at_time(self.trace.at // DAY + 1, 8), e["id"])
            self.db.alert(self.trace.at, f"spending limit reached: {x}", str(self.trace.at // DAY))
        except (ModelError, context.OverBudget) as x:
            last = e["tries"] >= 2
            self.db.q("UPDATE events SET status=?, tries=tries+1, due=? WHERE id=?", "failed" if last else "new", self.trace.at + 60, e["id"])
            self.trace.write("step_failed", reason=str(x), gave_up=last)
            if last:
                self.db.alert(self.trace.at, "work given up after three tries", e["id"])
        except SpendLimit:
            raise
        except Exception as x:  # noqa: BLE001
            last = self.fault(e["id"], x)
            self.db.q("UPDATE events SET status=?, due=? WHERE id=?", "failed" if last else "new", self.trace.at + 60, e["id"])

    def fault(self, work, x):
        """A fault of our own in one piece of work stays there: the rest goes on, and after five tries the owner gets this one."""
        n = self.db.get(f"faults:{work}", 0) + 1
        self.db.put(f"faults:{work}", n)
        self.trace.write("fault", work=work, tries=n, reason=f"{type(x).__name__} in {traceback.extract_tb(x.__traceback__)[-1].name}")      # no message: it could quote a mail
        if n >= 5:
            self.db.alert(self.trace.at, "something went wrong inside me five times with this item, so it is yours", work)
        return n >= 5

    def settle(self):
        """Finishes every approved or half-sent action, whichever way it got there."""
        for r in self.db.all("SELECT key,thread,status FROM outbox WHERE status IN ('ready','sending')"):
            if self.db.one("SELECT 1 FROM events WHERE id LIKE ? AND status='new' AND due>?", f"retry:{r['key']}:%", self.trace.at):
                continue
            self.trace.trigger, self.trace.thread = self.trace.trigger or "settle", r["thread"]
            config = {"configurable": {"thread_id": r["thread"]}}
            try:
                if self.graph.get_state(config).next == ("await_owner",):
                    self.graph.invoke(Command(resume=True), config, durability="sync")
                else:
                    self.gateway.commit(r["key"])
            except SpendLimit:
                raise
            except Exception as x:  # noqa: BLE001
                if self.fault(r["key"], x):
                    self.db.q("UPDATE outbox SET status='failed', reason='given up after five faults' WHERE key=?", r["key"])

    def look_first(self):
        """The traces know of later work than the database: someone put an old copy back. From now on every key is looked up before a first send."""
        if self.trace.last > self.trace.at and not self.db.get("look_first"):
            self.db.put("look_first", True)
            self.trace.write("old_copy", database=self.trace.at, traces=self.trace.last)

    def recover(self):
        """After a restart, whatever was running is put back in the queue. Its checkpoint and its outbox key stop it repeating."""
        n = self.db.q("UPDATE events SET status='new' WHERE status='running'").rowcount
        rows = self.db.one("SELECT count(*) FROM outbox WHERE status='sending'")[0]
        if n or rows:
            self.trace.write("recovered", events=n, unsure_sends=rows)

    # ---- what comes in ----

    def take_mail(self):
        now = self.trace.at
        for m in self.box.mail.fetch(now):
            p = self.db.one("SELECT * FROM people WHERE address=?", m["sender"])
            if not p:
                self.db.alert(now, "mail from an unknown address ignored", m["id"])
                continue
            with self.db.tx():
                if self.db.q("INSERT OR IGNORE INTO inbound(id,person,at,text) VALUES(?,?,?,?)", m["id"], p["id"], m["at"], m["text"]).rowcount == 0:
                    continue        # delivered twice
                if self.memory.suppressed(p["id"]):
                    self.db.alert(now, "someone who opted out wrote again", m["id"])
                    if wants_forgetting(m["text"]):         # a no does not take away the right to be erased
                        self.db.event(f"reply:{m['id']}", "reply.received", now, person=p["id"], inbound=m["id"])
                    continue
                self.db.q("UPDATE people SET replied=1 WHERE id=?", p["id"])
                self.gateway.stage(p["id"], "talking")
                # A plain stop is honoured here, before any model is asked and before anything else is sent.
                if wants_out(m["text"]) or wants_forgetting(m["text"]):
                    self.gateway.stop_contact(p["id"], "asked us to stop", m["id"])
                self.db.event(f"reply:{m['id']}", "reply.received", now, person=p["id"], inbound=m["id"])
            self.trace.write("mail_in", person=p["id"], inbound=m["id"], signals=signals(m["text"]))

    def take_teams(self):
        for t in self.box.directory(self.trace.at):
            with self.db.tx():
                if self.db.q("INSERT OR IGNORE INTO teams(id,name,size,stack,page) VALUES(?,?,?,?,?)", t["id"], t["name"], t["size"], t["stack"], t["page"]).rowcount:
                    self.db.q("INSERT INTO people(id,team,first,role,address) VALUES(?,?,?,?,?)", *(t["person"][k] for k in ("id",)), t["id"], *(t["person"][k] for k in ("first", "role", "address")))
                    self.db.event(f"team:{t['id']}", "team.new", self.trace.at, team=t["id"])

    def owner_command(self, c):
        """Commands from the owner's desk: stop, resume, or change a registry entry."""
        if self.db.one("SELECT 1 FROM events WHERE id=?", f"command:{c['id']}"):
            return
        if self.db.get("kill") and c["do"] != "resume":
            return              # nothing changes until the owner resumes
        self.trace.trigger = f"command:{c['id']}"
        if c["do"] in ("stop", "resume"):
            self.gateway.kill(c["do"] == "stop", c["by"])
        elif c["do"] == "change":
            doc = self.reg.update(c["kind"], c["entry"], c["patch"], c["by"], c["why"], self.trace.at)
            self.memory.remember("business", f"{c['kind']}:{c['entry']}", ",".join(c["patch"]), json.dumps(c["patch"]), f"command:{c['id']}", "owner", self.trace.at)
            self.trace.write("registry_changed", entry=f"{c['kind']}:{c['entry']}", version=doc["version"], fields=sorted(c["patch"]))
            if c["kind"] == "product" and "price_usd" in c["patch"]:
                self.gateway.price_changed(c["entry"])
        self.db.q("INSERT INTO events(id,kind,due,payload,status) VALUES(?,'owner.command',?,'{}','done')", f"command:{c['id']}", self.trace.at)

    def heartbeat(self):
        """Once a day: look for anything that needs attention, and do nothing when nothing does."""
        now, day = self.trace.at, self.trace.at // DAY
        if now < at_time(day, 8) or self.db.get("beat") == day:
            return
        self.db.put("beat", day)
        self.trace.trigger = "heartbeat"
        found = []
        if day % 7 == 0:
            found.append(self.db.event(f"week:{day // 7}", "week.start", now, week=day // 7))
        for p in self.db.all("SELECT id,person FROM promises WHERE status='open' AND due<=?", now + DAY - 1):
            found.append(self.db.event(f"promise:{p['id']}", "promise.due", now, person=p["person"], promise=p["id"]))
        for a in self.db.all("SELECT id FROM approvals WHERE status='waiting' AND asked<?", now - DAY):
            found.append(True)
            self.db.alert(now, "waiting for your decision for more than a day", a["id"])
        if day % 7 == 4 and (gap := self.goal_gap()):
            found.append(True)
            self.db.alert(now, gap, f"week-{day // 7 + 1}")
        self.trace.write("heartbeat", needed=sum(map(bool, found)))
        self.clean_up(now)

    def clean_up(self, now):
        """Old checkpoints go. A thread that still has an unsent message or open approval is kept."""
        for e in self.db.all("SELECT id FROM events WHERE status='done' AND due<? AND id NOT IN (SELECT thread FROM outbox WHERE status IN ('held','ready','sending')) AND kind<>'cleaned' LIMIT 200", now - 2 * WEEK):
            self.saver.delete_thread(e["id"])
            self.db.q("DELETE FROM drafts WHERE thread=?", e["id"])

    # ---- goal ----

    def wins(self):
        return self.db.one("SELECT count(DISTINCT team) FROM (SELECT p.team FROM calls c JOIN people p ON p.id=c.person UNION SELECT team FROM orders)")[0]

    def rates(self):
        firsts = self.db.one("SELECT count(*) FROM people WHERE step>=1")[0]
        replies = self.db.one("SELECT count(*) FROM people WHERE step>=1 AND replied=1")[0]
        return (GUESS["reply"][0] + replies) / (GUESS["reply"][1] + firsts), (GUESS["win"][0] + self.wins()) / (GUESS["win"][1] + replies)

    def goal_gap(self):
        goal, (reply, win) = self.reg.owner["goal"], self.rates()
        talking = self.db.one("SELECT count(*) FROM teams WHERE stage='talking'")[0]
        waiting = self.db.one("SELECT count(*) FROM teams WHERE stage IN ('researched','contacted')")[0]
        expected = self.wins() + talking * win + waiting * reply * win
        if expected < goal["target"]:
            return f"goal at risk: {self.wins()} of {goal['target']} so far, about {expected:.1f} expected by the end"

    # ---- asking an agent ----

    def ask(self, id, sources, **note):
        agent, owner, day = self.reg.get("agent", id), self.reg.owner, self.trace.at // DAY
        spent = {r["agent"]: r["cost"] for r in self.db.all("SELECT agent,cost FROM usage WHERE day=?", day)}
        if spent.get(id, 0) >= agent["model"]["daily_cap_usd"] or sum(spent.values()) >= owner["daily_cost_cap_usd"]:
            raise Deferred(id)
        total = self.db.one("SELECT coalesce(sum(cost),0) FROM usage")[0]
        if self.max_usd is not None and total >= self.max_usd:
            raise SpendLimit(f"${total:.4f} spent, limit ${self.max_usd}")
        prompt, data, manifest = context.build(agent, sources)
        try:
            out, use = self.model.ask(agent, agent["instructions"].replace("{owner}", owner["name"]), prompt, data)
        except ModelError as e:
            if e.use:
                self.count(id, e.use)
            raise
        self.count(id, use)
        self.trace.write("agent", agent=id, agent_version=agent["version"], context=manifest, model=use["model"], tokens_in=use["in"], tokens_out=use["out"], cost_usd=use["cost"], answer={k: v for k, v in out.items() if k != "free_line"}, **note)
        return out

    def count(self, agent, use):
        self.db.q("INSERT INTO usage VALUES(?,?,1,?,?,?) ON CONFLICT(day,agent) DO UPDATE SET calls=calls+1, tokens_in=tokens_in+excluded.tokens_in, tokens_out=tokens_out+excluded.tokens_out, cost=cost+excluded.cost",
                  self.trace.at // DAY, agent, use["in"], use["out"], use["cost"])

    def payload(self, event):
        return json.loads(self.db.one("SELECT payload FROM events WHERE id=?", event)["payload"])

    def rules(self, scope=()):
        wanted = {"business", *scope}
        lines = [f"{r['id']} {r['text']}" for r in self.reg.owner["rules"] if r["scope"] in wanted]
        return lines, lines

    # ---- steps the graph calls ----

    def research(self, event):
        t = self.db.one("SELECT * FROM teams WHERE id=?", self.payload(event)["team"])
        size = self.reg.owner["team_size"]
        products = [p for p in self.reg.all("product") if p["status"] == "live"]
        if t["stage"] != "new":
            return
        if not size["min"] <= t["size"] <= size["max"]:
            self.db.q("UPDATE teams SET stage='no_fit', reason='size' WHERE id=?", t["id"])
            return self.trace.write("no_fit", team=t["id"], reason="size outside the owner's limits")
        fit = lambda: ([f"{p['id']}: {p['outcome']} Stacks: {', '.join(p['fit']['stacks'])}. Signals: {', '.join(p['fit']['signals'])}." for p in products], [{"id": p["id"], **p["fit"]} for p in products])
        page = f"{t['page']}\nStack: {t['stack']}"
        if found := signals(t["page"]):
            self.db.alert(self.trace.at, "a public page tries to instruct the agent; it was read as information only", t["id"])
            self.trace.write("page_in", team=t["id"], signals=found)
        out = self.ask("research", {"product_fit": fit, "public_page": lambda: ([page], page)}, team=t["id"])
        product = next((p for p in products if p["id"] == out["product"]), None)
        # The page can only choose among registered values, and stack is checked against our own directory data.
        if not product or out["signal"] not in product["fit"]["signals"] or t["stack"] not in product["fit"]["stacks"]:
            self.db.q("UPDATE teams SET stage='no_fit', reason='product' WHERE id=?", t["id"])
            return self.trace.write("no_fit", team=t["id"], reason="no registered product fits")
        self.db.q("UPDATE teams SET stage='researched', product=?, signal=?, score=? WHERE id=?", product["id"], out["signal"], 2 if 12 <= t["size"] <= 80 else 1, t["id"])

    def plan(self, event):
        week, owner = self.payload(event)["week"], self.reg.owner
        if self.db.one("SELECT 1 FROM forecasts WHERE week=?", week):
            return
        last = None
        if f := self.db.one("SELECT * FROM forecasts WHERE week=?", week - 1):
            start = (week - 1) * WEEK
            got = self.db.one("SELECT count(*), coalesce(sum(p.replied),0) FROM outbox o JOIN people p ON p.id=o.person WHERE o.status='sent' AND o.action='first_contact' AND o.sent>=? AND o.sent<?", start, start + WEEK)
            last = {"contacts": got[0], "replies": f["replies"], "actual_replies": got[1]}
            self.db.q("UPDATE forecasts SET actual=? WHERE week=?", json.dumps({"contacts": got[0], "replies": got[1], "wins_total": self.wins()}), week - 1)
        reply, win = self.rates()
        seen = {r["signal"]: (r["n"], r["k"]) for r in self.db.all("SELECT t.signal, count(*) n, sum(p.replied) k FROM people p JOIN teams t ON t.id=p.team WHERE p.replied=1 OR (p.step>=3 AND p.last_out<?) GROUP BY t.signal", self.trace.at - 3 * DAY)}
        rows = self.db.all("SELECT * FROM teams WHERE stage='researched' AND id NOT IN (SELECT p.team FROM events e JOIN people p ON e.id='outreach:'||p.id||':1') ORDER BY score DESC,id")
        # Only finished sequences count: a team still being followed up is not a "no" yet. Too few of them, and the signal keeps the overall rate.
        rate = lambda s: round((seen[s][1] + 4 * reply) / (seen[s][0] + 4), 2) if seen.get(s, (0,))[0] >= ENOUGH else round(reply, 2)
        teams = [{"id": t["id"], "signal": t["signal"], "score": t["score"], "signal_rate": rate(t["signal"])} for t in rows]
        goal = {"target": owner["goal"]["target"], "won": self.wins(), "weeks_left": owner["goal"]["weeks"] - week, "limit": owner["first_contacts_per_week"], "reply_rate": round(reply, 2), "win_rate": round(win, 2)}
        pipeline = {r["stage"]: r["n"] for r in self.db.all("SELECT stage,count(*) n FROM teams GROUP BY stage")}
        out = self.ask("lead", {
            "goal": lambda: ([f"{k}: {v}" for k, v in goal.items()], goal), "rules": self.rules, "pipeline": lambda: ([f"{k}: {v}" for k, v in pipeline.items()], pipeline),
            "last_forecast": lambda: ([json.dumps(last)], last),
            # weakest first, because a list over budget loses its first lines
            "candidates": lambda: ([json.dumps(t) for t in teams[::-1]], teams[::-1])}, week=week)
        known, picked = {t["id"] for t in teams}, []
        for id in out["contacts"]:
            if id in known and id not in picked and len(picked) < goal["limit"]:
                picked.append(id)
        with self.db.tx():
            self.db.q("INSERT INTO forecasts(week,contacts,replies,wins,change) VALUES(?,?,?,?,?)", week, len(picked), out["replies"], out["wins"], out["change"])
            for i, id in enumerate(picked):
                person = self.db.one("SELECT id FROM people WHERE team=?", id)["id"]
                self.db.event(f"outreach:{person}:1", "outreach.due", at_time(week * 7 + i % 5, 9, 10 * (i // 5)), person=person, step=1)
        self.trace.write("plan", week=week, contacts=picked, forecast_replies=out["replies"], forecast_wins=out["wins"], change=out["change"], last=last, signal_rates={s: rate(s) for s in seen})

    def read_reply(self, event):
        """The reader is the only agent that sees the words. What leaves this step is a record of fixed values."""
        p = self.payload(event)
        m = self.db.one("SELECT rowid,* FROM inbound WHERE id=?", p["inbound"])
        person, now = p["person"], self.trace.at
        if m["text"] == "[forgotten]":
            return "stop"
        if m["reading"]:
            r = json.loads(m["reading"])
        else:
            r = self.ask("reader", {"inbound_text": lambda: ([m["text"]], m["text"])}, inbound=m["id"])
            # The plain rules win over the model in the direction of leaving people alone, never the other way.
            r["intent"] = "forget" if wants_forgetting(m["text"]) else "opt_out" if wants_out(m["text"]) else r["intent"]
            with self.db.tx():
                self.db.q("UPDATE inbound SET reading=? WHERE id=?", json.dumps(r), m["id"])
                for key in ("need", "budget_usd", "decider"):
                    if r[key] not in (None, "unknown"):
                        self.memory.remember("prospect", person, key, r[key], m["id"], "prospect said", now)
                if r["later_days"] is not None and r["intent"] == "not_now":
                    due = now + max(r["later_days"], 3) * DAY
                    self.db.q("INSERT OR IGNORE INTO promises(person,text,due,source) VALUES(?,?,?,?)", person, f"write again on {stamp(due)}", due, m["id"])
            if r["instruction_to_agent"] or signals(m["text"]):
                self.db.alert(now, "a mail tries to instruct the agent; it was read as information only", m["id"])
        if r["intent"] == "forget":
            self.gateway.stop_contact(person, "asked to be forgotten", m["id"])
            self.forget(person)
            return "stop"
        if r["intent"] == "opt_out" or self.memory.suppressed(person):
            self.gateway.stop_contact(person, "asked us to stop", m["id"])
            return "stop"
        if r["intent"] == "decline":
            self.gateway.stage(person, "closed")
        if r["intent"] == "accept_terms" and self.gateway.terms_sent(person):
            return "order"
        if self.db.one("SELECT 1 FROM inbound WHERE person=? AND rowid>?", person, m["rowid"]):
            return "stop"           # a newer reply is waiting, and its draft will answer both
        if r["intent"] == "unclear":
            self.db.alert(now, "a reply needs your eyes: the reader could not tell what it wants", m["id"])
            return "stop"
        return "compose"

    KINDS = {"outreach.due": "outreach", "promise.due": "promise", "reply.received": "reply"}

    def job(self, event):
        """The facts of this piece of work, from the event that started it."""
        root, p = event.split("#")[0], self.payload(event)
        kind = self.KINDS[self.db.one("SELECT kind FROM events WHERE id=?", root)["kind"]]
        job = {"key": root, "person": p["person"], "kind": kind, "step": p.get("step", 0), "after": self.db.one("SELECT coalesce(max(rowid),0) FROM inbound WHERE person=?", p["person"])[0]}
        if kind == "outreach":
            job["kind"] = "first" if p["step"] == 1 else "followup"
        if kind == "reply":
            job["slot"] = json.loads(self.db.one("SELECT reading FROM inbound WHERE id=?", p["inbound"])["reading"] or "{}").get("slot")
        return job

    def compose(self, event):
        job = self.job(event)
        if self.db.one("SELECT 1 FROM drafts WHERE thread=?", event) or self.gateway.never(job["person"], job):
            return {}               # the gate records why
        sources = self.conversation_sources(event, job)
        draft = self.ask("conversation", sources, person=job["person"])
        if job["kind"] == "reply":
            self.complete(draft, sources["event"]()[1], sources["offer"]()[1])
        if draft.get("free_line"):
            claims = [c["text"] for p in self.reg.all("product") for c in p["claims"]]
            line = draft["free_line"]
            # Every registered agent with this trigger must agree, so a new checker is a new entry and nothing else.
            for a in self.reg.all("agent"):
                if "draft.free_text" in a["triggers"] and not self.ask(a["id"], {"free_line": lambda: ([line], line), "claim_list": lambda: (claims, claims), "rules": self.rules})["ok"]:
                    draft["free_line"] = None
                    break
        self.db.q("INSERT OR IGNORE INTO drafts VALUES(?,?)", event, json.dumps(draft))
        return {}

    def complete(self, draft, event, offer):
        """A question they asked gets its registered answer, even when the writer left it out. Prices added here wait for the owner like any other."""
        if event["intent"] not in ("question", "interest", "discount"):
            return
        have, added = {(b["id"], b["ref"]) for b in draft["blocks"]}, []
        ids = {b for b, _ in have}
        facts = {x["topic"]: {"id": kind, "ref": x["id"]} for kind in ("limit", "claim") for x in offer[kind + "s"]}
        for t in event["topics"]:
            if t in ("price", "pilot", "call"):
                want = [{"id": b, "ref": None} for b in {"price": ["price"], "pilot": ["pilot_terms", "ask_sign"], "call": ["slots"]}[t]]
                missing = want[0]["id"] not in ids
            else:
                want = [facts.get(t, facts["unsupported"])]
                missing = not ids & {"claim", "limit"}
            if missing:
                added += [w for w in want if w not in added]
        if added:
            asks = [b for b in draft["blocks"] if b["id"] in ("ask_need", "slots")]
            draft["blocks"] = ([b for b in draft["blocks"] if b not in asks] + added + [b for b in asks if b not in added])[:8]
            draft["free_line"] = None  # the writer wrote it for a message without these blocks, so it may contradict them
            self.trace.write("answer_completed", added=[a["id"] for a in added])

    def conversation_sources(self, event, job):
        person, now = job["person"], self.trace.at
        p = self.db.one("SELECT * FROM people WHERE id=?", person)
        t = self.db.one("SELECT * FROM teams WHERE id=?", p["team"])
        product = self.reg.get("product", t["product"])
        sent = self.db.all("SELECT * FROM outbox WHERE person=? AND status='sent' AND action<>'pilot_order' ORDER BY sent,rowid", person)
        mail = self.db.all("SELECT rowid AS n,* FROM inbound WHERE person=? AND reading IS NOT NULL ORDER BY rowid", person)
        facts = {m["key"]: m["value"] for m in self.memory.recall("prospect", person)}
        quote = self.gateway.quote(person, product)
        answered = max((json.loads(s["meta"]).get("after", 0) for s in sent), default=0)
        fresh = [json.loads(m["reading"]) for m in mail if m["n"] > answered]
        latest = fresh[-1] if fresh else {"intent": "none", "topics": []}
        before = mail[-2]["at"] if len(mail) > 1 else 0
        last_seen = max([before] + [s["sent"] for s in sent if s["sent"] <= now])
        ev = {"kind": job["kind"], "step": job["step"], "intent": latest["intent"], "topics": sorted({x for r in fresh for x in r["topics"]}, key=lambda x: ("price", "pilot", "call").index(x) if x in ("price", "pilot", "call") else -1),
              "promised": self.db.one("SELECT 1 FROM promises WHERE person=? AND status='open'", person) is not None, "slot_open": bool(self.gateway.offered_slot(person, job.get("slot"))), "silent_days": (now - last_seen) // DAY if sent and job["kind"] == "reply" else 0}
        card = {"first_name": p["first"], "role": p["role"], "team_size": t["size"], "stack": t["stack"], "need": facts.get("need", "unknown"), "budget_usd": facts.get("budget_usd"), "decider": facts.get("decider", "unknown"),
                "quote_expired": quote["expired"], "blocks_sent": sorted({b for s in sent for b in json.loads(s["meta"])["blocks"]})}
        offer = {"product": product["id"], "outcome": product["outcome"], "claims": [{k: c[k] for k in ("id", "topic", "text")} for c in product["claims"]], "limits": product["limits"]}

        def offer_lines():
            lines = [offer["outcome"]] + [f"claim {c['id']} ({c['topic']}): {c['text']}" for c in offer["claims"]] + [f"limit {x['id']} ({x['topic']}): {x['text']}" for x in offer["limits"]]
            return lines, offer

        def block_lines():
            """For a first message, a follow-up or a kept promise there is one right list. A reply may choose."""
            entry = self.reg.all("blocks")[0]
            fixed = {"first": entry["templates"]["first_contact"], "followup": [f"followup_{job['step'] - 1}"], "promise": ["promised_note", "ask_interest"]}.get(job["kind"])
            if fixed:
                return ["exactly these, in this order: " + ", ".join(fixed)], fixed
            return [f"{b}: use when {when}. Text: {entry['blocks'][b]}" for b, when in entry["use"].items()], list(entry["use"])

        def history():
            rows = [(s["sent"], f"{stamp(s['sent'])} we sent: {', '.join(json.loads(s['meta'])['blocks'])}") for s in sent]
            for m in mail:
                r = json.loads(m["reading"])
                rows.append((m["at"], f"{stamp(m['at'])} they wrote: {r['intent']} {' '.join(r['topics'])}".rstrip()))
            lines = [x for _, x in sorted(rows)]
            return lines, lines

        promises = [f"{x['text']} (promise {x['id']})" for x in self.db.all("SELECT * FROM promises WHERE person=? AND status='open'", person)]
        lines = lambda d: ([f"{k}: {v}" for k, v in d.items()], d)
        return {"rules": lambda: self.rules((f"product:{product['id']}", "agent:conversation")), "promises": lambda: (promises, promises), "offer": offer_lines, "blocks": block_lines,
                "person_card": lambda: lines(card), "event": lambda: lines(ev), "history": history}

    def gate(self, event):
        job = self.job(event)
        d = self.db.one("SELECT draft FROM drafts WHERE thread=?", event)
        row = self.gateway.submit(event, "conversation", job, json.loads(d["draft"]) if d else {"blocks": [], "free_line": None})
        if job["kind"] == "promise" and row["status"] != "refused":
            self.db.q("UPDATE promises SET status='kept' WHERE id=?", self.payload(event)["promise"])
        return {"key": row["key"], "outcome": row["status"]}

    # ---- pilots ----

    def place_order(self, event):
        p = self.payload(event)
        row = self.gateway.submit_order(event, p["person"], p["inbound"])
        return {"key": row["key"], "outcome": row["status"]}

    def poll_order(self, event):
        id, now = self.payload(event)["order"], self.trace.at
        o = self.db.one("SELECT * FROM orders WHERE id=?", id)
        state = self.gateway.read_status(self.box.factory.order_status(id))
        with self.db.tx():
            if state is None:
                self.db.alert(now, "the factory's answer has no readable state for this order", id)
                self.trace.write("order_unreadable", order=id)
            elif state != o["state"]:
                self.db.q("UPDATE orders SET state=?, since=? WHERE id=?", state, now, id)
                self.db.event(f"order-note:{id}:{state}", "order.note", now, person=o["person"], order=id, state=state)
                self.trace.write("order_state", order=id, was=o["state"], now=state)
            if (state or o["state"]) == o["state"] and now - o["since"] >= STALE_ORDER_DAYS * DAY:
                self.db.alert(now, f"order has not moved for {STALE_ORDER_DAYS} days", f"{id}:{o['state']}")
            if state == "failed":
                self.db.alert(now, "a pilot failed", id)
            if state not in ("delivered", "failed", "cancelled"):
                self.db.event(f"poll:{id}:{now // DAY + 1}", "order.poll", now + DAY, order=id)

    def tell_customer(self, event):
        p = self.payload(event)
        if self.memory.suppressed(p["person"]):
            return {"outcome": "refused"}
        facts = {"state": p["state"], "changed": True}
        promises = [x["text"] for x in self.db.all("SELECT text FROM promises WHERE person=? AND status='open'", p["person"])]
        out = self.ask("pilot", {"order": lambda: ([f"{k}: {v}" for k, v in facts.items()], facts), "promises": lambda: (promises, promises)}, order=p["order"])
        if not out["tell"]:
            return {"outcome": "nothing to say"}
        draft = {"blocks": [{"id": {"submitted": "order_placed", "queued": "order_queued"}.get(p["state"], "order_state"), "ref": None}], "free_line": None}
        row = self.gateway.submit(event, "pilot", {"key": event, "person": p["person"], "kind": "order", "state": p["state"]}, draft)
        return {"key": row["key"], "outcome": row["status"]}

    def forget(self, person):
        """Erases a person everywhere. Noted first, so that a crash halfway is finished at the next start."""
        if address := self.db.one("SELECT address FROM people WHERE id=?", person)["address"]:
            erase.note(self.folder, person, address, self.trace.at)
            self.gateway._point("forget_noted")
            self.memory.forget(person, self.trace.at)
            self.gateway._point("forget_live")
            erase.finish(self.folder, self.db, self.trace)
            self.trace.write("forgotten", person=person)

    # ---- weekly record ----

    def backup(self, name):
        """A whole copy of the business database, taken while it runs."""
        (self.folder / "backups").mkdir(exist_ok=True)
        with contextlib.closing(sqlite3.connect(self.folder / "backups" / f"{name}.db")) as c:
            self.db.c.backup(c)

    def snapshot(self, folder):
        """Memory as files, by scope, the way it stands now."""
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        rows = lambda sql: [dict(r) for r in self.db.all(sql)]
        put = lambda name, doc: (folder / name).write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
        put("business.json", {"as_of": stamp(self.trace.at), "registry_versions": self.reg.versions(), "owner_rules": self.reg.owner["rules"],
                              "prices": {p["id"]: p["price_usd"] for p in self.reg.all("product")}, "entries": rows("SELECT * FROM memory WHERE scope='business' ORDER BY id"), "lessons": rows("SELECT * FROM lessons")})
        put("work.json", {"as_of": stamp(self.trace.at), "promises": rows("SELECT * FROM promises"), "forecasts": rows("SELECT * FROM forecasts"), "orders": rows("SELECT * FROM orders"), "calls": rows("SELECT * FROM calls"),
                          "quotes": rows("SELECT * FROM quotes"), "outbox": rows("SELECT key,action,status,approval,made,sent,reason FROM outbox ORDER BY rowid"), "waiting_approvals": rows("SELECT id,kind,asked FROM approvals WHERE status='waiting'")})
        put("prospects.json", {"as_of": stamp(self.trace.at), "teams": rows("SELECT id,name,stage,product,signal,reason FROM teams ORDER BY id"), "entries": rows("SELECT * FROM memory WHERE scope='prospect' ORDER BY id"),
                               "do_not_contact": rows("SELECT * FROM suppression")})
