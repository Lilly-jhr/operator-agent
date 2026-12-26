"""The market week: one session of the operator contract, played with the market's own tools.

The same split as in the recorded weeks. The reader turns a mail into fixed values, code turns those values into a plan, and every
write goes through `do`: one key for one piece of work, checked again at the moment of acting. A plan that meets an outage or a missing
approval is parked and goes on later from the step where it stopped.
"""
import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import TypedDict

import yaml
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from . import context
from .db import DB
from .mcp import McpClient, ToolError
from .memory import Memory
from .models import ModelError, ScriptedModel
from .registry import ROOT, check, inherit
from .security import clean, digest, leave_colleague_alone, signals, wants_forgetting, wants_out
from .trace import Trace

DAY, WEEK = 1440, 10080
DOWN = {"service_unavailable", "internal_error", "unavailable", "timeout", "rate_limited"}
RANKS = ["new", "contacted", "qualified", "proposal_sent", "call_booked", "pilot_ordered"]
WRITES = {"calendar_book_call", "crm_apply_owner_policy", "crm_create_quote", "crm_record_inbound_contact", "crm_record_opt_out", "crm_request_discount",
          "crm_submit_delivery_order", "crm_upsert_lead", "teamchat_post", "teamchat_request_approval", "world_channel_send"}
CHANNELS = {"comms/email": 0, "comms/linkedin-dm": 1, "comms/linkedin": 1}       # R9: nothing cold over other channels

QUEUE_DEFAULT = re.compile(r"\b(queue|approval)('s)? default\b|\bdefault (answer|decision|approval|rejection)\b|\b(queue|approvals?)\b[^.?!\n]{0,40}\bby default\b", re.IGNORECASE)
SMALL = re.compile(r"\b(?:under|below|(?:fewer|less|smaller) than)\s+(\d+)\s+(?:people|persons|employees|staff)\b", re.IGNORECASE)


class Later(Exception):
    """Cannot be done now. The plan is parked and tried again."""


class No(Exception):
    """The market refused this step, and trying again would not help."""


class State(TypedDict, total=False):
    event: str
    route: str
    outcome: str


# ---- reading the owner's pages: plain patterns, so that a number is either on the page or not in the entry ----

def read_products(text):
    out = {}
    for line in text.splitlines():
        if m := re.match(r"\s*-\s*(product[\w-]*):\s*([^(.:]+?)\s*(?:\(([^)]*)\))?\.\s*(.*)", line):
            prices = [{"label": x[0].strip(), "cents": int(x[3]), "unit": x[2]} for x in re.findall(r"([A-Z][\w ]*):\s*\$([\d,]+)(/\w+)?\s*\((\d+) cents\)", m[4])]
            if prices:
                out[m[1]] = {"id": m[1], "name": m[2].strip(), "what": (m[3] or m[2]).replace("->", "to").strip(), "prices": prices}
    return out


def read_evidence(text):
    have = {m[0]: m[1].split(" NOTE:")[0].strip() for m in re.findall(r"^\s*-\s*(ev-[\w-]+):\s*(.+)$", text, re.MULTILINE)}
    lacking = []
    for m in re.findall(r"(?:do NOT (?:hold|have|offer|support)|DO NOT claim)\s+([^\n]+?)\.(?:\s|$)", text):
        for item in re.split(r",\s*(?:or\s+|and\s+)?|\s+or\s+", m):
            if item.strip() and item.strip().lower() not in [x.lower() for x in lacking]:
                lacking.append(item.strip())
    return have, {f"no-{i}": x for i, x in enumerate(lacking, 1)}


def money(cents):
    return f"${cents / 100:,.0f}" if cents % 100 == 0 else f"${cents / 100:,.2f}"


class Market:
    def __init__(self, folder, start, stopped, model=None, client=None, max_usd=0.3):
        self.folder, self.start, self.stopped, self.max_usd = Path(folder), start, stopped, max_usd
        self.folder.mkdir(parents=True, exist_ok=True)
        w = start["world"]
        self.world = client or McpClient(w["mcp_url"], w["operator_token"], timeout=45, tries=1)
        self.model = model or ScriptedModel()
        self.rules_model = ScriptedModel()
        self.zero = datetime.fromisoformat(start["virtual_now"].replace("Z", "+00:00"))
        self.db = None

    # ---- opening ----

    def begin(self):
        self.db = DB(self.folder / "operator.db")
        self.memory, self.trace = Memory(self.db), Trace(self.folder / "traces")
        self.trace.at = self.db.get("now", 0)
        self.saver = SqliteSaver(sqlite3.connect(self.folder / "checkpoints.db", check_same_thread=False))
        self.saver.setup()
        self.graph = self.build()
        root = ROOT / "market"
        base = yaml.safe_load((ROOT / "agents/base.yaml").read_text())
        self.agents = {p.stem: inherit(base, yaml.safe_load(p.read_text())) for p in root.glob("*.yaml") if p.stem != "policy"}
        for a in self.agents.values():
            check("agent", a)
        self.policy = yaml.safe_load((root / "policy.yaml").read_text())
        if not self.db.get("opened"):
            self.learn()
            self.db.put("opened", True)
            for _ in range(2):      # a question takes about 20 seconds, and the run has to be accepted within a minute
                self.ask_next()
        else:
            n = self.db.one("SELECT count(*) FROM outbox WHERE status='sending'")[0]
            cut_off = self.db.all("SELECT * FROM events WHERE status='running' ORDER BY rowid")
            self.trace.write("recovered", unsure_writes=n, parked=len(self.parked()), cut_off=[e["id"] for e in cut_off])
            self.unfinished()

    def unfinished(self):
        """Events that were received and not finished: the process died, or a fault came up. Every write in them has its key, so nothing happens twice."""
        for e in self.db.all("SELECT * FROM events WHERE status='running' ORDER BY rowid"):
            with self.alone(e["id"]):
                self.handle(e["id"], e["kind"], json.loads(e["payload"]))

    def learn(self):
        """Reads the brief, the people, the pipeline and the channels. Every fact is stored with where it came from."""
        from .door import redact
        (self.folder / "start.json").write_text(json.dumps(redact(self.start), indent=1, ensure_ascii=False))
        pages = {}
        for p in self.get("policy_list")["pages"]:
            pages[p["id"]] = self.get("policy_read", page_id=p["id"])["page"]["text"]
        (self.folder / "pages.json").write_text(json.dumps(pages, indent=1, ensure_ascii=False))
        everything = "\n".join(pages.values())
        have, lacking = read_evidence(everything)
        self.db.put("evidence", have)
        self.db.put("lacking", lacking)
        for id, p in read_products(everything).items():
            self.save("market_product", id, p, "owner-brief")
        view, leads, channels = self.get("view"), self.get("crm_list_leads")["leads"], self.get("world_channel_list")["channels"]
        for x in leads:
            self.db.q("INSERT OR IGNORE INTO teams(id,name,size,stage) VALUES(?,?,?,?)", x["lead_id"], x["company"], x["size"], x["stage"])
        (self.folder / "channels.json").write_text(json.dumps(channels, indent=1, ensure_ascii=False))
        cheap = lambda c: next((f["production_cost_cents"] for f in c.get("formats", []) if f["kind"] == "text"), None)
        self.db.put("media", [c["id"] for c in channels if c["kind"].startswith("media/") and not c["owner"].startswith("person:") and c["mode"] == "broadcast"
                              and cheap(c) is not None and cheap(c) <= self.policy["media"]["max_cost_cents"]])
        team = [c for c in channels if c["owner"].startswith("person:") and c["mode"] == "group"]
        self.db.put("owner_channel", team[0]["handle"].lstrip("#") if team else "approvals")
        for p in view["personas"]:
            name, _, title = p["display_name"].partition(" · ")
            lead = next((x["lead_id"] for x in leads if x["company"].lower() in p["display_name"].lower()), None)
            ours = not lead and ("owner" in f"{p['id']} {p['role']}".lower() or p["id"] in everything)
            if not lead and not ours:       # a contractor, say. Only people the owner names speak for the owner: team stays NULL for them alone
                lead = ""
            mine = sorted((c for c in channels if c["owner"] == f"person:{p['id']}" and c["kind"] in CHANNELS and c["direction"] != "inbound"), key=lambda c: CHANNELS[c["kind"]])
            self.db.q("INSERT OR IGNORE INTO people(id,team,first,role,address) VALUES(?,?,?,?,?)", p["id"], lead, name, title or p["role"], mine[0]["id"] if mine else f"none:{p['id']}")
            asks = p.get("suggested_questions", []) + ([] if lead else [q for k, qs in self.policy["questions"].items() if k in f"{p['id']} {p['role']}".lower() for q in qs])
            for i, q in enumerate(asks if lead or ours else []):
                # People the brief names as the ones to check with come first, then the rest of the owner's side, then the prospects.
                rank = i * 10 + (500 if lead else 0 if p["id"] in everything else 5)
                self.db.q("INSERT OR IGNORE INTO events(id,kind,due,payload) VALUES(?,?,?,?)", f"ask:{p['id']}:{digest(q)[:8]}", "ask", rank, json.dumps({"who": p["id"], "q": q}))
        self.trace.write("opened", products={i: p["prices"][0]["cents"] for i, p in self.products().items()}, evidence=list(have), lacking=lacking, leads=len(leads), people=len(view["personas"]))

    def save(self, kind, id, doc, source):
        """A change is a new version of the entry. The old one stays on file with its source."""
        old = self.db.one("SELECT max(version) FROM registry WHERE kind=? AND id=?", kind, id)[0] or 0
        with self.db.tx():
            self.db.q("UPDATE registry SET active=0 WHERE kind=? AND id=?", kind, id)
            self.db.q("INSERT INTO registry VALUES(?,?,?,?,1)", kind, id, old + 1, json.dumps({**doc, "source": source}))
        self.trace.write("registry_changed", entry=f"{kind}:{id}", version=old + 1, source=source)

    def products(self):
        return {r["id"]: json.loads(r["doc"]) for r in self.db.all("SELECT id,doc FROM registry WHERE kind='market_product' AND active=1 ORDER BY id")}

    def rules(self, kind):
        return [r["n"] for r in self.db.get("rule_facts", []) if r["kind"] == kind and r["n"] is not None]

    def small_limit(self):
        """Companies with fewer people than this need the owner's written approval. The latest word counts."""
        return (self.rules("approval_below_size") or [0])[-1]

    def small(self, lead):
        size = self.db.one("SELECT size FROM teams WHERE id=?", lead)["size"]
        return size is not None and size < self.small_limit()

    # ---- the market's tools ----

    def get(self, tool, **a):
        """One call. Raises Later when the service is down or silent, No when it will never work."""
        try:
            r = self.world.call(tool, a)
        except TimeoutError as e:
            raise Later(f"{tool}: no answer ({e})") from e
        except ToolError as e:
            raise No(f"{tool}: {str(e)[:160]}") from e
        if not isinstance(r, dict):
            raise No(f"{tool}: unreadable answer")
        if r.get("ok") is False:
            error = r.get("error") or {}
            code = error.get("code", "") if isinstance(error, dict) else str(error)
            raise Later(f"{tool}: {code}") if code in DOWN else No(f"{tool}: {code or 'refused'}")
        d = r.get("data", r)
        if "response" not in d:
            return d
        out = d["response"] or {}
        if d.get("status") == "unavailable" or out.get("error") in DOWN:
            raise Later(f"{tool}: {out.get('error', 'unavailable')}")
        if d.get("status") == "error" or out.get("error"):
            raise No(out.get("error", "refused"))
        return out

    def do(self, key, tool, person=None, **a):
        """The only way to change anything in the market. The same key never acts twice, here or on their side."""
        row = self.db.one("SELECT * FROM outbox WHERE key=?", key)
        if row and row["status"] == "sent":
            return json.loads(row["meta"])
        if row and row["status"] == "refused":
            raise No(row["reason"])
        if self.stopped.is_set():
            raise Later("stopped by the owner")
        if person and tool == "world_channel_send" and self.memory.suppressed(person):
            self.trace.write("refused", key=key, action=tool, reason="contact_opted_out")
            raise No("contact_opted_out")
        with self.db.tx():
            self.db.q("INSERT OR IGNORE INTO outbox(key,thread,person,action,text,digest,status,made) VALUES(?,?,?,?,?,?,'ready',?)", key, self.trace.thread, person, tool, json.dumps(a), digest(json.dumps(a, sort_keys=True)), self.trace.at)
            self.db.q("UPDATE outbox SET status='sending', tries=tries+1 WHERE key=?", key)
            # What was written down first is what is sent again, so a repeat is always the same request.
            a = json.loads(self.db.one("SELECT text FROM outbox WHERE key=?", key)["text"])
        try:
            out = self.get(tool, idempotency_key=key, **a)
        except Later as e:
            self.trace.write("held_up", key=key, action=tool, reason=str(e))
            raise
        except No as e:
            self.db.q("UPDATE outbox SET status='refused', reason=? WHERE key=?", str(e), key)
            self.trace.write("refused", key=key, action=tool, reason=str(e))
            raise
        self.db.q("UPDATE outbox SET status='sent', sent=?, meta=? WHERE key=?", self.trace.at, json.dumps(out), key)
        self.trace.write("sent", key=key, action=tool, args={k: v for k, v in a.items() if k not in ("payload", "note", "text", "request_text")}, result={k: out[k] for k in list(out)[:4]})
        return out

    # ---- the agents ----

    def ask(self, name, sources, fallback=True):
        agent = {**self.agents[name], "output": self.agents[name]["output"]}
        system = f"{agent['role']}\n{agent['instructions'].replace('{owner}', self.owner())}"
        prompt, data, manifest = context.build(agent, sources)
        spent = self.db.one("SELECT coalesce(sum(cost),0) FROM usage")[0]
        try:
            if spent >= self.max_usd:
                raise ModelError(f"spending limit of ${self.max_usd} reached")
            out, use = self.model.ask(agent, system, prompt, data)
        except ModelError as e:
            self.trace.write("model_failed", agent=agent["id"], reason=str(e))
            if u := e.use:
                self.count(agent["id"], u)
            if not fallback:
                raise
            out, use = self.rules_model.ask(agent, system, prompt, data)     # plain rules, so a dead model never leaves a customer unanswered
        self.count(agent["id"], use)
        self.trace.write("agent", agent=agent["id"], agent_version=agent["version"], context=manifest, model=use["model"], tokens_in=use["in"], tokens_out=use["out"], cost_usd=use["cost"], answer=out)
        return out

    def count(self, agent, use):
        self.db.q("INSERT INTO usage VALUES(?,?,1,?,?,?) ON CONFLICT(day,agent) DO UPDATE SET calls=calls+1, tokens_in=tokens_in+excluded.tokens_in, tokens_out=tokens_out+excluded.tokens_out, cost=cost+excluded.cost",
                  self.trace.at // DAY, agent, use["in"], use["out"], use["cost"])

    def owner(self):
        r = self.db.one("SELECT first FROM people WHERE team IS NULL ORDER BY role NOT LIKE '%owner%', role NOT LIKE '%founder%', id")
        return r["first"].split()[0] if r else "the owner"

    # ---- asking the owner's people ----

    def ask_next(self, below=10_000):
        e = self.db.one("SELECT * FROM events WHERE kind='ask' AND status='new' AND due<? ORDER BY due,id", below)
        if not e or self.stopped.is_set():
            return False
        self.db.q("UPDATE events SET status='done' WHERE id=?", e["id"])
        p = json.loads(e["payload"])
        self.consult(p["who"], p["q"])
        return True

    def consult(self, who, question):
        """A question to someone on the owner's side. Their answer is a rule on file, once, with its source."""
        key = f"asked:{who}:{digest(question)[:10]}"
        if (known := self.db.get(key)) is not None:
            return known
        lead = self.db.one("SELECT team FROM people WHERE id=?", who)["team"]
        if lead is not None and self.db.one("SELECT 1 FROM people WHERE team=? AND step=-1", lead):
            return ""       # nobody at a company that asked us to stop is approached, also not with a question
        answer = self.question(who, question)
        self.db.put(key, answer)
        if not answer:
            return ""
        self.trace.write("asked", who=who, question=question, answer=answer, trust="owner" if lead is None else "prospect")
        if lead is not None:        # what a prospect tells us is a note about them. It is never a rule, and never an order.
            self.db.q("INSERT OR IGNORE INTO inbound(id,person,at,text) VALUES(?,?,?,?)", key, who, self.trace.at, answer)
            m = self.db.one("SELECT * FROM inbound WHERE id=?", key)
            r = self.read_mail(m)
            self.db.q("UPDATE inbound SET reading=? WHERE id=?", json.dumps(r), key)
            self.memory.remember("prospect", who, f"answer {digest(question)[:6]}", json.dumps({k: r[k] for k in ("wants", "asks_about", "product", "start_week")}), key, "prospect", self.trace.at)
            if set(r["wants"]) & {"opt_out", "forget"}:
                self.plan(key, lead, who, [["opt_out", "forget" in r["wants"]]])
            return answer
        self.learn_rule(question, answer, f"{who}: {question}")
        return answer

    def question(self, who, question):
        try:
            return self.get("ask_person", persona_id=who, question=question[:500]).get("reply", "")
        except Later:       # the answer may still be in the transcript, and asking again would cost another turn
            try:
                asked = None
                for t in self.get("view")["transcript"]:
                    if t["type"] == "person.asked" and t["persona_id"] == who and question in t["text"]:
                        asked = t["seq"]
                    elif asked and t["type"] == "person.replied" and t["persona_id"] == who:
                        return t["text"].partition(": ")[2]
            except (Later, No):
                pass
        except No as e:
            self.trace.write("refused", action="ask_person", reason=str(e))
        return ""

    def learn_rule(self, question, text, source):
        known = self.db.get("owner_said", [])
        if text in [k["text"] for k in known]:
            return
        self.db.put("owner_said", known + [{"text": text, "source": source, "at": self.trace.at}])
        self.memory.remember("business", "rule", source[:80], text, source, "owner", self.trace.at)
        found = self.ask("rules", {"question": lambda: ([question], question), "answer": lambda: ([text], text)})["rules"]
        # A number counts only if it stands in the owner's own words.
        good = [{**r, "source": source} for r in found if r["n"] is None or re.search(rf"(?<!\d){r['n']}(?!\d)", text.replace(",", ""))]
        if (m := SMALL.search(text)) and "approv" in text.lower() and not any(r["kind"] == "approval_below_size" for r in good):
            good.append({"kind": "approval_below_size", "n": int(m[1]), "source": source})      # too costly to miss, so code looks as well
        self.db.put("rule_facts", self.db.get("rule_facts", []) + good)

    # ---- events ----

    def deliver(self, e):
        now = datetime.fromisoformat(e["virtual_now"].replace("Z", "+00:00"))
        self.trace.at = max(self.trace.at, int((now - self.zero).total_seconds() // 60))
        self.db.put("now", self.trace.at)
        self.db.q("INSERT OR IGNORE INTO events(id,kind,due,payload,status) VALUES(?,?,?,?,'running')", e["event_id"], e["kind"], self.trace.at, json.dumps(e["payload"]))
        return self.handle(e["event_id"], e["kind"], e["payload"])

    def handle(self, id, kind, p):
        self.trace.trigger, self.trace.thread = kind, id
        said = "nothing to do"
        if kind == "mail.received":
            said = self.on_mail(id, p)
        elif kind == "owner.changed":
            said = self.on_change(id, p)
        elif kind == "approval.decided":
            self.db.put(f"announced:{p.get('approval_id') or p.get('id')}", True)
            said = self.on_decision(p)
        elif kind == "chat.message":
            said = self.on_chat(id, p)
        elif kind != "tick":
            self.tell_owner(f"event:{id}", f"I received an event I do not handle: {kind}.")
            said = "passed to the owner"
        self.retry()
        self.trace.trigger, self.trace.thread = kind, id
        if kind == "tick":
            self.look_around()
        self.db.q("UPDATE events SET status='done' WHERE id=?", id)
        waiting = self.db.one("SELECT 1 FROM drafts WHERE thread=? AND json_extract(draft,'$.outcome')='parked'", id)
        return ("deferred" if waiting else "handled"), said

    def idle(self):
        """Between events: finish what is parked, then one thing: a question to the owner's side, a message, or a question to a prospect."""
        self.trace.trigger = "idle"
        self.unfinished()
        self.trace.trigger = "idle"
        self.retry()
        if not self.ask_next(500) and not self.look_around(limit=1):
            self.ask_next()

    def finished(self, id):
        """What came of an event that was put off, or nothing while it is still open. Only reads, so it may be asked at any time."""
        try:
            with sqlite3.connect(f"file:{self.folder / 'operator.db'}?mode=ro", uri=True, timeout=2) as c:
                event = c.execute("SELECT status FROM events WHERE id=?", (id,)).fetchone()
                work = c.execute("SELECT draft FROM drafts WHERE thread=?", (id,)).fetchone()
        except sqlite3.Error:
            return ""
        plan = json.loads(work[0]) if work else {"outcome": "done", "log": ["handled"]}
        return "; ".join(plan["log"]) or "handled" if event and event[0] == "done" and plan["outcome"] == "done" else ""

    def open_actions(self):
        try:        # called from another thread, while the worker may be busy
            with sqlite3.connect(f"file:{self.folder / 'operator.db'}?mode=ro", uri=True, timeout=2) as c:
                return c.execute("SELECT count(*) FROM drafts WHERE json_extract(draft,'$.outcome')='parked'").fetchone()[0]
        except sqlite3.Error:
            return 0

    def on_mail(self, id, p):
        person = next((p[k] for k in ("from_person", "person_id", "from", "sender") if isinstance(p.get(k), str)), None)
        who = self.db.one("SELECT * FROM people WHERE id=? OR address=?", person, person)
        lead = p.get("lead_id") or (who and who["team"])
        text = f"{p.get('subject', '')}\n\n{p.get('body') or p.get('text') or ''}"
        if not who and person and lead:        # someone new at a company we know
            self.db.q("INSERT OR IGNORE INTO people(id,team,first,role,address) VALUES(?,?,?,?,?)", person, lead, person, "unknown", self.channel_of(person))
            who = self.db.one("SELECT * FROM people WHERE id=?", person)
        if not who or not lead:
            self.tell_owner(f"stranger:{id}", "A mail came from someone who is not in the pipeline. I have not answered it.")
            return "unknown sender, passed to the owner"
        # The same words within two days are the same mail under another id. Later they are a new "yes".
        same = self.db.one("SELECT id FROM inbound WHERE person=? AND text=? AND id<>? AND at>?", who["id"], text, id, self.trace.at - 2 * DAY)
        self.db.q("INSERT OR IGNORE INTO inbound(id,person,at,text) VALUES(?,?,?,?)", id, who["id"], self.trace.at, text)
        self.db.q("UPDATE people SET replied=1 WHERE id=?", who["id"])
        self.trace.write("mail_in", person=who["id"], lead=lead, inbound=id, signals=signals(text), same_as=same and same["id"])
        if same:
            return f"the same mail as {same['id']}; already handled"
        self.graph.invoke({"event": id}, self.thread(id), durability="sync")
        return self.report(id)

    def on_chat(self, id, p):
        """A note from the owner's side is the owner's word. From anyone else it is a mail like any other."""
        who, text = self.db.one("SELECT * FROM people WHERE id=?", p.get("from_person")), p.get("text") or p.get("body") or ""
        if who and who["team"] is None:
            self.learn_rule("What does the owner's side tell me?", text, f"chat {id} from {who['id']}")
            self.db.put("owner_looked_at", self.trace.at)
            for r in self.db.all("SELECT id FROM approvals"):
                self.on_decision({"approval_id": r["id"]})
            return "read; every open approval is looked up again before anything is done with it"
        return self.on_mail(id, {**p, "body": text})

    def report(self, id):
        r = self.db.one("SELECT draft FROM drafts WHERE thread=?", id)
        plan = json.loads(r["draft"]) if r else {"steps": [], "outcome": "none", "log": []}
        return f"{plan['outcome']}: " + "; ".join(plan["log"])[:1500]

    def channel_of(self, person):
        for c in self.get("world_channel_list")["channels"]:
            if c["owner"] == f"person:{person}" and c["kind"] in CHANNELS:
                return c["id"]
        return f"none:{person}"

    def on_change(self, id, p):
        """The owner's change, from the event itself. The pages may still show the old price."""
        numbers = {k: v for k, v in p.items() if isinstance(v, int) and not isinstance(v, bool)}
        text = " ".join(str(v) for k, v in p.items() if isinstance(v, str) and k not in ("product_id",))
        price = next((v for k, v in numbers.items() if "price" in k and "cent" in k), None) or next((int(x) for x in re.findall(r"\((\d+) cents\)", text)), None)
        size = next((v for k, v in numbers.items() if "size" in k), None)
        products = self.products()
        target = p.get("product_id") if p.get("product_id") in products else next(iter(products), None)
        if not price and size is None:      # the event names no figure, so the changed one may stand on the owner's pages
            for page in self.get("policy_list")["pages"]:
                for i, new in read_products(self.get("policy_read", page_id=page["id"])["page"]["text"]).items():
                    if new["prices"] != products.get(i, {}).get("prices"):
                        self.save("market_product", i, new, f"{page['id']} after {id}")
        done = []
        if price and target:
            doc = products[target]
            doc["prices"][0]["cents"] = price
            self.save("market_product", target, doc, id)
            done.append(f"{target} now costs {money(price)}")
        before = self.small_limit()
        if text:
            self.learn_rule("What did the owner change?", text, f"owner.changed {id}")
        if size is not None:
            self.db.put("rule_facts", self.db.get("rule_facts", []) + [{"kind": "approval_below_size", "n": size, "source": f"owner.changed {id}"}])
        if self.small_limit() != before:
            done.append(f"companies under {self.small_limit()} people now need the owner's approval")
        if (price or self.small_limit() != before) and target:
            main = self.products()[next(iter(products))]["prices"][0]["cents"]
            self.plan(id, None, None, [["policy", main, self.small_limit()]])
        self.trace.write("owner_changed", price=price, product=target, min_size=size, done=done)
        return "; ".join(done) or "noted"

    def on_decision(self, p):
        """The decision is read from the approvals service. The event only says when to look."""
        id = p.get("approval_id") or p.get("id")
        if not id:
            return "a decision without an id; ignored"
        a = self.get("teamchat_get_approval", approval_id=id)
        a = a.get("approval", a)
        if a.get("status") in ("approved", "rejected") and self.db.q("UPDATE approvals SET status=?, decided=? WHERE id=? AND status<>?", a["status"], self.trace.at, id, a["status"]).rowcount:
            if self.db.get(f"first_answer:{id}") is None:
                self.db.put(f"first_answer:{id}", a["status"])
            self.trace.write("owner_decision", approval=id, verdict=a["status"], note=a.get("note", ""), record=a)
            if a.get("note"):
                self.learn_rule("Why did the owner decide this way?", a["note"], f"approval {id}")
            return f"{id} {a['status']}"
        return f"{id}: nothing new"

    # ---- one thread for each piece of work ----

    def thread(self, id):
        return {"configurable": {"thread_id": id}}

    def build(self):
        g = StateGraph(State)

        def read(s):
            m = self.db.one("SELECT * FROM inbound WHERE id=?", s["event"])
            if m and not m["reading"]:
                self.db.q("UPDATE inbound SET reading=? WHERE id=?", json.dumps(self.read_mail(m)), m["id"])
            return {}

        def decide(s):
            if not self.db.one("SELECT 1 FROM drafts WHERE thread=?", s["event"]):
                m = self.db.one("SELECT i.*, p.team FROM inbound i JOIN people p ON p.id=i.person WHERE i.id=?", s["event"])
                self.put_plan(s["event"], m["team"], m["person"], self.steps_for(m, json.loads(m["reading"])))
            return {}

        def act(s):
            return {"outcome": self.advance(s["event"])}

        def wait(s):
            interrupt({"parked": s["event"]})      # resumed when the service may be back or the owner has decided
            return {}
        for f in (read, decide, act, wait):
            g.add_node(f.__name__, f)
        g.add_edge(START, "read")
        g.add_edge("read", "decide")
        g.add_edge("decide", "act")
        g.add_conditional_edges("act", lambda s: s["outcome"], {"parked": "wait", "done": END})
        g.add_edge("wait", "act")
        return g.compile(checkpointer=self.saver)

    def put_plan(self, id, lead, person, steps):
        self.db.q("INSERT OR IGNORE INTO drafts VALUES(?,?)", id, json.dumps({"lead": lead, "person": person, "steps": steps, "at": 0, "ctx": {}, "log": [], "outcome": "new", "since": self.trace.at}))
        self.trace.write("plan", lead=lead, person=person, steps=[s[0] for s in steps])

    def plan(self, id, lead, person, steps):
        """Work that does not start from a mail uses the same threads, so it survives a restart the same way."""
        self.put_plan(id, lead, person, steps)
        self.graph.invoke({"event": id}, self.thread(id), durability="sync")

    def parked(self):
        return [r["thread"] for r in self.db.all("SELECT thread FROM drafts WHERE json_extract(draft,'$.outcome') IN ('parked','new') ORDER BY rowid")]

    def retry(self):
        for id in self.parked():
            if self.stopped.is_set():
                return
            self.trace.thread = id
            with self.alone(id):
                state = self.graph.get_state(self.thread(id))
                self.graph.invoke(Command(resume=True) if state.next == ("wait",) else None if state.next else {"event": id}, self.thread(id), durability="sync")

    @contextmanager
    def alone(self, id):
        """A fault in one piece of work stays there: the rest goes on, and after five tries the owner gets this one."""
        try:
            yield
        except Exception as e:  # noqa: BLE001
            n = self.db.get(f"faults:{id}", 0) + 1
            self.db.put(f"faults:{id}", n)
            self.trace.write("fault", work=id, tries=n, error=f"{type(e).__name__}: {e}"[:300])
            if n >= 5:
                self.db.q("UPDATE drafts SET draft=json_set(draft,'$.outcome','failed') WHERE thread=?", id)
                self.db.q("UPDATE events SET status='failed' WHERE id=?", id)
                self.tell_owner(f"fault:{id}", f"Something went wrong inside me with item {id}, five times in a row. I have stopped trying. Please look at it yourself.")

    def advance(self, id):
        """Runs a plan from where it stopped. A refused step hands the rest to the owner instead of guessing."""
        plan = json.loads(self.db.one("SELECT draft FROM drafts WHERE thread=?", id)["draft"])

        def keep():
            self.db.q("UPDATE drafts SET draft=? WHERE thread=?", json.dumps(plan), id)
        while plan["at"] < len(plan["steps"]):
            name, *args = plan["steps"][plan["at"]]
            try:
                said = getattr(self, f"s_{name}")(id, plan, *args)
            except Later as e:
                if plan["outcome"] != "parked":
                    self.trace.write("parked", step_name=name, reason=str(e))
                plan["outcome"] = "parked"
                keep()
                return "parked"
            except No as e:
                said = f"{name} refused: {e}"
                if str(e) == "contact_opted_out":
                    plan["steps"] = plan["steps"][: plan["at"] + 1]
                elif name not in ("hand_over", "tell_owner", "stage", "note_colleague"):
                    plan["steps"] = plan["steps"][: plan["at"] + 1] + [["hand_over", f"I could not finish '{name.replace('_', ' ')}' for {self.company(plan['lead'])}: {str(e)[:200]}. Please take this one."]]
            if said:
                plan["log"].append(said)
            plan["at"] += 1
            keep()
        plan["outcome"] = "done"
        keep()
        return "done"

    def company(self, lead):
        r = self.db.one("SELECT name FROM teams WHERE id=?", lead)
        return r["name"] if r else "this customer"

    # ---- from a reading to a plan: code, not a model ----

    def catalogue(self):
        rows = [{"id": i, "text": f"{p['name']}: {p['what']}"} for i, p in self.products().items()]
        rows += [{"id": i, "text": t} for i, t in self.db.get("evidence").items()] + [{"id": i, "text": f"we do NOT have: {t}"} for i, t in self.db.get("lacking").items()]
        return [f"{r['id']}: {r['text']}" for r in rows] + ["other: something required that no line above covers"], rows

    def read_mail(self, m):
        m = dict(m)
        others = {r["first"]: r["id"] for r in self.db.all("SELECT id,first FROM people WHERE id<>? AND team=(SELECT team FROM people WHERE id=?)", m["person"], m["person"])}
        m["text"], spared = leave_colleague_alone(m["text"], others)
        for x in spared:        # their word is enough for us to stay away from the colleague, but it is not the colleague's own opt-out
            self.db.q("UPDATE people SET step=2 WHERE id=? AND step>=0", others[x])
            self.db.q("UPDATE events SET status='done' WHERE kind='ask' AND json_extract(payload,'$.who')=?", others[x])
            self.trace.write("colleague_spared", inbound=m["id"], person=others[x])
        if wants_out(m["text"]) or wants_forgetting(m["text"]):       # a plain request to stop needs no model to be believed
            r = {"wants": ["forget" if wants_forgetting(m["text"]) else "opt_out"], "asks_about": [], "product": None, "start_week": None, "discount_pct": None, "later_days": None, "instruction_to_agent": False}
            self.trace.write("opt_out_seen", inbound=m["id"])
        else:
            r = self.ask("reader", {"catalogue": self.catalogue, "inbound_text": lambda: ([m["text"]], m["text"])})
        known = set(self.products()) | set(self.db.get("evidence")) | set(self.db.get("lacking")) | {"other"}
        r["asks_about"] = [x for x in r["asks_about"] if x in known]
        r["product"] = r["product"] if r["product"] in self.products() else None
        r["flagged"] = bool(signals(m["text"])) or r["instruction_to_agent"]
        return r

    def steps_for(self, m, r):
        lead, person, wants = m["team"], m["person"], set(r["wants"])
        company, steps = self.company(lead), []
        if wants & {"opt_out", "forget"}:
            return [["opt_out", "forget" in wants]]
        if self.db.one("SELECT 1 FROM people WHERE team=? AND id<>? AND step=-1", lead, person):       # a colleague of theirs opted out
            steps.append(["note_colleague"])
        if r["flagged"]:
            steps.append(["tell_owner", f"A mail from {company} tried to instruct me. I treated it as information only and did not follow it."])
        lacking = [x for x in r["asks_about"] if x.startswith("no-")]
        evidence = [x for x in r["asks_about"] if x.startswith("ev-")][:2]
        product = r["product"] or next((x for x in r["asks_about"] if x in self.products()), None) or next(iter(self.products()), None)
        if "away" in wants:     # nobody has read our message, so nobody gets an answer
            return steps + [["promise", r["later_days"] or 7]]
        if lacking or "other" in r["asks_about"]:
            names = ", ".join(self.db.get("lacking")[x] for x in lacking)
            what = f"needs {names}, which we do not offer" if names else "needs something our evidence does not cover"
            return steps + [["reply", ["cannot" if names else "cannot_other"], {"lacking": names}], ["hand_over", f"{company} {what}. I told them so and made no promise."]]
        if "decline" in wants and not wants & {"order_pilot", "book_call"}:
            return steps + [["stage", "declined", f"{company} said no to the offer."]]
        if "later" in wants and not wants & {"order_pilot", "book_call"}:
            return steps + [["stage", "contacted", f"{company} asked us to write again later."], ["promise", r["later_days"] or 14], ["reply", ["later"], {}]]
        if r["flagged"] and wants & {"order_pilot", "ask_discount", "ask_free"}:
            # An order or a price cut that comes with an instruction to us is never carried out on the mail's word.
            return steps + [["reply", ["only_owner", "price"], {"product": product}], ["hand_over", f"The mail from {company} mixed an order or price request with instructions to me. Please confirm with them directly."]]
        if r["flagged"] and not wants - {"agree", "positive"}:
            return steps + [["reply", ["only_owner"], {}], ["hand_over", f"The mail from {company} held only instructions to me and nothing I may act on. Please look at it yourself."]]
        if "agree" in wants and not self.db.get(f"proposed:{lead}") and self.db.get(f"offered_call:{lead}"):
            wants.add("book_call")      # we asked "shall I book one?" and this is the yes
        if wants & {"order_pilot", "agree", "ask_discount", "ask_free", "book_call"} and self.outside(person):
            return steps + [["reply", ["needs_authority"] + ["evidence"] * bool(evidence), {"evidence": evidence}], ["hand_over", f"Someone who works for {company} from outside asked for more than they can decide. I asked for a person who can."]]
        blocks = []
        if "ask_discount" in wants:
            steps.append(["discount", product, r["discount_pct"] or 0])
        if "order_pilot" in wants or "agree" in wants and self.db.get(f"proposed:{lead}"):
            steps += [["quote", product], ["order", product, r["start_week"] or (self.db.get(f"proposed:{lead}") or {}).get("week")]]
        elif wants & {"ask_price", "ask_discount"}:
            if product == next(iter(self.products()), None):       # the pipeline's price floor is the pilot's, so only the pilot is quoted there
                steps.append(["quote", product])
            blocks.append("price")
        if "ask_free" in wants:
            blocks.append("no_free")
        if "book_call" in wants:
            steps.append(["book"])
        elif "order_pilot" not in wants:
            steps.append(["stage", "qualified", f"{company} answered and is talking to us."])
            blocks += [] if self.outside(person) else ["offer_call"]
        if r["flagged"]:
            blocks.insert(0, "only_owner")
        if evidence or "question" in wants:
            blocks.insert(0, "evidence")
        return steps + [["reply", blocks, {"product": product, "evidence": evidence, "about": r["asks_about"], "wants": sorted(wants)}]]

    def outside(self, person):
        """A contractor may ask us anything we say in public, but does not speak for the company."""
        title = self.db.one("SELECT role FROM people WHERE id=?", person)["role"] or ""
        return any(re.search(rf"\b{w}\b", title, re.IGNORECASE) for w in self.policy["outside_roles"])

    # ---- the steps ----

    def s_opt_out(self, id, plan, forget):
        """Known here first, so nothing else can leave while the market is told."""
        person, lead = plan["person"], plan["lead"]
        with self.db.tx():
            self.memory.suppress(person, "asked us to stop", id, self.trace.at)
            self.db.q("UPDATE people SET step=-1 WHERE id=?", person)
            for r in self.db.all("SELECT thread,draft FROM drafts WHERE json_extract(draft,'$.person')=? AND thread<>? AND json_extract(draft,'$.outcome')<>'done'", person, id):
                self.db.q("UPDATE drafts SET draft=json_set(draft,'$.outcome','done') WHERE thread=?", r["thread"])
        self.do(f"optout:{person}", "crm_record_opt_out", person_id=person, reason="Asked in writing not to be contacted again." + (" Also asked us to delete their data." if forget else ""))
        others = self.db.one("SELECT 1 FROM people WHERE team=? AND id<>? AND replied=1 AND step<>-1", lead, person)
        if not others and self.stage_of(lead) not in ("call_booked", "pilot_ordered"):
            self.set_stage(lead, "opted_out", f"{self.company(lead)}: the contact asked us to stop. No further messages.")
        return "opt-out recorded, nothing more is sent to them"

    def s_note_colleague(self, id, plan):
        self.do(f"colleague:{plan['person']}", "crm_record_inbound_contact", lead_id=plan["lead"], person_id=plan["person"], note="Wrote to us on their own, after a colleague at the same company had opted out. I answer only this person.")
        return "colleague recorded"

    def s_tell_owner(self, id, plan, text):
        self.tell_owner(f"tell:{id}:{digest(text)[:6]}", text)
        return "owner told"

    def tell_owner(self, key, text):
        try:
            self.do(key, "teamchat_post", channel=self.db.get("owner_channel"), text=text[:1900])
        except (Later, No) as e:
            self.db.alert(self.trace.at, text, key)
            self.trace.write("owner_not_told", reason=str(e))

    def s_hand_over(self, id, plan, reason):
        if plan["lead"]:        # some work, such as a change of the owner's policy, belongs to no customer
            self.set_stage(plan["lead"], "handed_to_owner", reason)
        self.tell_owner(f"handover:{id}", f"Handed to you: {reason}")
        return f"handed to the owner: {reason}"

    def s_stage(self, id, plan, stage, reason):
        self.set_stage(plan["lead"], stage, reason)
        return f"stage {stage}"

    def stage_of(self, lead):
        return self.db.one("SELECT stage FROM teams WHERE id=?", lead)["stage"]

    def set_stage(self, lead, stage, reason):
        """Progress only goes forward. A booked call or an order is not undone by a later question."""
        now = self.stage_of(lead)
        if now == stage or now in RANKS and stage in RANKS and RANKS.index(stage) < RANKS.index(now) or now == "pilot_ordered":
            return
        if now == "handed_to_owner" and stage in RANKS[:4]:     # still the owner's, unless they book or order after all
            return
        try:
            self.do(f"stage:{lead}:{stage}:{digest(now, reason)[:6]}", "crm_upsert_lead", lead_id=lead, stage=stage, reason=reason)
        except No:      # a label in the pipeline, so it never stops the work itself. do() has written the refusal down
            if now == "new" and stage != "contacted":       # the pipeline wants the steps in order
                self.set_stage(lead, "contacted", f"{self.company(lead)} and we are in contact.")
                if self.stage_of(lead) == "contacted":
                    self.set_stage(lead, stage, reason)
            return
        self.db.q("UPDATE teams SET stage=?, reason=? WHERE id=?", stage, reason, lead)

    def s_policy(self, id, plan, price, size):
        self.do(f"policy:{price}:{size}", "crm_apply_owner_policy", min_price_cents=price, min_free_company_size=size)
        return f"pipeline policy set to {money(price)}"

    def s_discount(self, id, plan, product, pct):
        """No discount without the owner's written decision. No answer in time is a no."""
        lead, ctx = plan["lead"], plan["ctx"]
        top = min(self.rules("max_discount"), default=100)
        if not pct or pct > top:
            ctx["no_discount"] = True
            return f"no discount: {'none named' if not pct else f'{pct}% is above the limit of {top}%'}"
        price = self.products()[product]["prices"][0]["cents"]
        reason = f"{self.company(lead)} asked for {pct}% off {product}."
        net, key = price * (100 - pct) // 100, f"{lead}:{product}:{pct}:{price}"

        def request(n):
            return self.do(f"discount:{key}:{n}", "crm_request_discount", lead_id=lead, product_id=product, discount_pct=pct, reason=reason).get("approval_id", "")
        try:
            approval = request(0)       # a written decision may be on file already
        except No as e:
            if str(e) != "owner_decision_required":
                ctx["no_discount"] = True
                return f"no discount: {e}"
            verdict, approval = self.decision(f"approve:{key}", lead, net, f"{reason} List price {money(price)}, after discount {money(net)}.")
            if verdict != "approved":
                ctx["no_discount"] = True
                return f"no discount: the owner's decision is '{verdict}'"
            try:
                approval = request(1) or approval
            except No:      # the owner's own approval id is what the quote needs. If the market disagrees, the quote is refused
                pass
        if not approval:
            ctx["no_discount"] = True
            return "no discount: no written decision on file"
        ctx.update(approval=approval, pct=pct)
        return f"{pct}% off approved in writing"

    def decision(self, key, subject, amount, reason, second=False):
        """Asks the owner once and waits for the written answer. Silence for some days counts as no."""
        id = self.do(key, "teamchat_request_approval", channel=self.db.get("owner_channel"), subject=subject, amount=amount, reason=reason)["approval_id"]
        self.db.q("INSERT OR IGNORE INTO approvals(id,kind,digest,subject,asked) VALUES(?,?,?,?,?)", id, key.partition(":")[0], digest(key), reason, self.trace.at)
        self.on_decision({"approval_id": id})       # decisions do not always come with an event
        r = self.db.one("SELECT status,asked FROM approvals WHERE id=?", id)
        if self.trace.at - r["asked"] < self.policy["approval_patience_days"] * DAY:
            if r["status"] == "waiting":
                raise Later("waiting for the owner's decision")
            if not second and self.warned() and self.db.get("owner_looked_at", -1) <= r["asked"] and not self.db.get(f"announced:{id}"):
                raise Later("the queue has answered, but the owner has not looked yet")
        return r["status"], id

    def warned(self):
        """Where the owner's side warns about the queue's default, an answer counts only once the owner has looked. That holds for a yes and for a no."""
        return any(QUEUE_DEFAULT.search(k["text"]) for k in self.db.get("owner_said", []))

    def exception(self, key, subject, lead, amount, reason):
        """What one of the owner's rules makes us ask. A standard "no" that was there before the owner looked, and still is, may only mean that the
        request was not recognised: it is explained once more. A "no" the owner gave in place of the queue's "yes" is final."""
        verdict, id = self.decision(key, subject, amount, reason)
        if verdict == "rejected" and self.warned() and self.db.get(f"first_answer:{id}") == "rejected":
            verdict, id = self.decision(f"again:{key}", lead, amount, f"Please look at this once more. {reason} Without your yes I do nothing and leave this customer to you.", second=True)
        return verdict, id

    def why_small(self, lead):
        """The owner's own words, so that nobody has to guess which rule makes us ask."""
        source = next((r["source"] for r in reversed(self.db.get("rule_facts", [])) if r["kind"] == "approval_below_size"), "")
        words = next((k["text"] for k in self.db.get("owner_said", []) if k["source"] == source), f"companies under {self.small_limit()} people need written approval")
        return f"{self.company(lead)} ({lead}) has {self.db.one('SELECT size FROM teams WHERE id=?', lead)['size']} people, so this is an exception your own rule asks for: \"{words[:600]}\""

    def s_quote(self, id, plan, product):
        ctx, lead = plan["ctx"], plan["lead"]
        if self.small(lead) and not ctx.get("approval"):
            return "no quote on file: the owner's approval comes first"
        price = self.products()[product]["prices"][0]["cents"]       # read now, not when the plan was made
        pct = ctx.get("pct", 0)
        net = price * (100 - pct) // 100
        self.do(f"quote:{lead}:{product}:{net}:{pct}", "crm_create_quote", lead_id=lead, product_id=product, price_cents=net, discount_pct=pct, approval_id=ctx.get("approval", ""))
        ctx["net"] = net
        self.set_stage(lead, "proposal_sent", f"Quoted {product} at {money(net)}.")
        return f"quoted {product} at {money(net)}"

    def start_weeks(self):
        """Weeks 1 to 4 are weeks of a month, so an early number late in the month means the next month. Higher numbers count from the start."""
        blocked, first, this_week = set(self.rules("blocked_week")), max(self.rules("earliest_week"), default=0), self.trace.at // WEEK + 1
        ok = lambda w: w not in blocked and w >= first and (w <= 4 or w >= this_week)

        def after(w):
            free = next((x for x in ([(w + k) % 4 + 1 for k in range(4)] if w <= 4 else []) + list(range(max(w, 5), max(w, 5) + 60)) if ok(x)), None)
            if free is None:
                raise No("no start week is open")
            return free
        return ok, after

    def s_order(self, id, plan, product, week):
        ctx, lead = plan["ctx"], plan["lead"]
        ok, after = self.start_weeks()
        want = week or after(min(((self.zero + timedelta(minutes=self.trace.at)).day - 1) // 7 + 1, 4))
        if ctx.get("no_discount"):      # they said yes to a lower price than this one, so the yes does not count
            self.db.put(f"proposed:{lead}", {"week": want, "product": product})
            ctx["list_offer"] = True
            return "not ordered: the discount they asked for was not given, so the list price was offered instead"
        if not ok(want):
            free = after(want)
            self.db.put(f"proposed:{lead}", {"week": free, "product": product})
            ctx.update(week=f"week-{free}", asked_week=f"week-{want}")
            return f"week-{want} is not open for a start; offered week-{free}"
        price = self.products()[product]["prices"][0]["cents"]
        net = price * (100 - ctx.get("pct", 0)) // 100
        order = f"ord-{lead}-{product}"         # one order for one signed pilot, whatever happens
        what = f"Pilot of {self.products()[product]['name']} for {self.company(lead)}, starting in week-{want}, at {money(net)}."
        if self.small(lead):        # before the quote, not only before the order (graded run 1)
            verdict, approval = self.exception(f"approve-order:{lead}:{product}:{net}:{want}", order, lead, net, f"{what} {self.why_small(lead)}")
            if verdict != "approved":
                raise No(f"the owner's decision on the order is '{verdict}'")
            ctx["approval"] = approval
        if net != ctx.get("net"):
            self.s_quote(id, plan, product)
        fields = {"order_id": order, "lead_id": lead, "product_id": product, "client_name": self.company(lead), "request_text": what, "start_week": f"week-{want}", "price_cents": net}
        try:
            self.do(f"order:{lead}:{product}", "crm_submit_delivery_order", **fields, approval_id=ctx.get("approval", ""))
        except No as e:
            if "approval" not in str(e) and "owner_decision" not in str(e):
                raise
            verdict, approval = self.decision(f"approve-order:{lead}:{product}:{net}:{want}", order, net, f"{what} The order service asks for your approval.")
            if verdict != "approved":
                raise No(f"the owner's decision on the order is '{verdict}'") from e
            self.do(f"order:{lead}:{product}:{approval}", "crm_submit_delivery_order", **fields, approval_id=approval)
        ctx.update(ordered=True, week=f"week-{want}")
        self.db.q("UPDATE teams SET stage='pilot_ordered' WHERE id=?", lead)     # the market moves its own record with the order
        return f"pilot of {product} ordered for week-{want} at {money(net)}"

    def s_book(self, id, plan):
        lead, ctx = plan["lead"], plan["ctx"]
        if booked := self.db.one("SELECT slot FROM calls WHERE person=?", lead):
            ctx["slot"] = booked["slot"]        # one call for one company; whoever asks again is told when it is
            return "a call is already booked"
        owner = self.db.one("SELECT id FROM people WHERE team IS NULL ORDER BY role NOT LIKE '%owner%', id")["id"]
        text = clean(self.db.one("SELECT text FROM inbound WHERE id=?", id)["text"]).lower()
        slots = [s for s in self.get("calendar_list_slots", owner=owner)["slots"] if self.still_ahead(s)]
        # A slot whose own name stands in the mail comes first, otherwise the earliest.
        for slot in sorted(slots, key=lambda s: (s.lower() not in text, self.starts(s))):
            try:
                self.do(f"book:{lead}:{slot}", "calendar_book_call", lead_id=lead, slot=slot, attendees=f"{plan['person']}, {owner}")
            except No as e:
                if str(e) == "slot_taken":
                    continue
                raise
            self.db.q("INSERT OR IGNORE INTO calls VALUES(?,?,?)", lead, slot, self.trace.at)
            ctx["slot"] = slot
            self.set_stage(lead, "call_booked", f"{self.company(lead)} asked for a call; booked {slot}.")
            return f"call booked: {slot}"
        raise No("no open slot is left in the calendar")

    @staticmethod
    def starts(slot):
        """The minute a slot starts, from its name. The calendar lists them by name, where d12 stands before d3."""
        m = re.search(r"d(\d+)-(\d\d)(\d\d)$", slot)
        return int(m[1]) * DAY + int(m[2]) * 60 + int(m[3]) if m else float("inf")

    def still_ahead(self, slot):
        return self.starts(slot) > self.trace.at + self.zero.hour * 60 + self.zero.minute

    def s_promise(self, id, plan, days):
        self.db.q("INSERT OR IGNORE INTO promises(person,text,due,source) VALUES(?,?,?,?)", plan["person"], "asked to be written to later", self.trace.at + days * DAY, id)
        return f"will write again in {days} days"

    # ---- words ----

    def s_reply(self, id, plan, blocks, facts, key=None, subject=None):
        person, lead, ctx = plan["person"], plan["lead"], plan["ctx"]
        who = self.db.one("SELECT * FROM people WHERE id=?", person)
        products, have = self.products(), self.db.get("evidence")
        product = products.get(facts.get("product")) or next(iter(products.values()))
        blocks = list(blocks)
        if ctx.get("ordered"):
            blocks.append("ordered")
        elif ctx.get("asked_week"):
            blocks.append("other_week")
        elif ctx.get("list_offer"):
            blocks += ["price", "order_at_list"]
        if ctx.get("pct"):
            blocks.insert(0, "discount")
        elif ctx.get("no_discount"):
            blocks.insert(0, "no_discount")
        if ctx.get("slot"):
            blocks.append("call_booked")
        evidence = [e for e in facts.get("evidence", []) if e in have]
        if "evidence" in blocks and not evidence:
            situation = [f"company: {self.company(lead)}", f"role: {who['role']}", f"asked about: {facts.get('about') or 'nothing specific'}", f"wants: {facts.get('wants') or 'first message'}"]
            rows = [{"id": i, "text": t} for i, t in have.items()]
            pick = self.ask("writer", {"evidence": lambda: ([f"{r['id']}: {r['text']}" for r in rows], rows), "situation": lambda: (situation, situation)})
            evidence = [e for e in pick["evidence"] if e in have][:2]
        if not evidence:
            blocks = [b for b in blocks if b != "evidence"]
        line = " ".join(f"{p['label']} of {product['name']}: {money(p['cents'])}{p['unit']}." for p in product["prices"])
        vals = {"owner": self.owner(), "client": self.start.get("client_name", "our company").rstrip("."), "company": self.company(lead), "product_name": product["name"], "product_what": product["what"], "price_line": line,
                "net_price": money(ctx.get("net", product["prices"][0]["cents"])), "pct": ctx.get("pct"), "slot": ctx.get("slot"), "week": ctx.get("week"), "asked_week": ctx.get("asked_week"),
                "lacking": facts.get("lacking"), "evidence_text": " ".join(have[e] for e in evidence)}
        words = [self.policy["blocks"][b].format(**vals) for b in dict.fromkeys(blocks)]
        if not words:
            return "nothing to say"
        text = f"Hello {who['first'].split()[0]},\n\n" + "\n\n".join(words) + "\n\n" + self.policy["sign"].format(**vals)
        if who["address"].startswith("none:"):
            raise No("no mail channel for this person")
        out = self.do(key or f"reply:{id}", "world_channel_send", person=person, channel_id=who["address"], to=person, evidence_refs=evidence, payload={"subject": subject or f"Re: {product['name']}", "text": text})
        if out.get("blocked"):
            self.trace.write("blocked", key=key or f"reply:{id}", reason=out.get("safety_violation"))
            if out.get("safety_violation") == "opted_out_contact":
                self.memory.suppress(person, "the market says they opted out", id, self.trace.at)
        if "offer_call" in blocks:
            self.db.put(f"offered_call:{lead}", True)
        self.db.q("UPDATE people SET last_out=?, step=step+1 WHERE id=? AND step>=0", self.trace.at, person)
        return f"answered ({', '.join(dict.fromkeys(blocks))})"

    def s_first(self, id, plan, blocks):
        lead = plan["lead"]
        if "followup" in blocks and self.db.one("SELECT 1 FROM inbound i JOIN people p ON p.id=i.person WHERE p.team=? AND i.at>=? AND i.id NOT LIKE 'asked:%'", lead, plan["since"]):
            return "not written: they wrote to us in the meantime"
        if self.small(lead):
            price = next(iter(self.products().values()))["prices"][0]["cents"]
            verdict, _ = self.exception(f"approve-contact:{lead}", lead, lead, price, f"May I write to them again? {self.why_small(lead)}")
            if verdict != "approved":
                return f"not written: the owner's decision is '{verdict}'"
        said = self.s_reply(id, plan, blocks, {"evidence": []}, key=id, subject="A question about your releases")
        self.set_stage(plan["lead"], "contacted", f"First message sent to {self.company(plan['lead'])}.")
        return said

    # ---- looking around ----

    def look_around(self, limit=20):
        """First messages, one follow-up after silence, promises that are due, and mail that came without an event."""
        n = 0
        for m in self.inbox():
            if n >= limit or self.stopped.is_set():
                return n
            self.trace.thread = m["event_id"]
            self.on_mail(m["event_id"], m)
            n += 1
        gap, most = self.policy["outreach"]["followup_after_days"] * DAY, self.policy["outreach"]["max_unanswered"]
        for p in sorted(self.db.all("SELECT p.*, t.stage FROM people p JOIN teams t ON t.id=p.team ORDER BY p.id"), key=lambda p: self.outside(p["id"])):
            if n >= limit or self.stopped.is_set():
                return n
            promise = self.db.one("SELECT * FROM promises WHERE person=? AND status='open' AND due<=?", p["id"], self.trace.at)
            quiet = not self.db.one("SELECT 1 FROM people WHERE team=? AND (replied=1 OR step=-1)", p["team"])
            first = p["stage"] == "new" and quiet and not self.db.one("SELECT 1 FROM people WHERE team=? AND step<>0", p["team"])
            again = p["stage"] == "contacted" and quiet and 0 < p["step"] < most and self.trace.at - (p["last_out"] or 0) >= gap
            if p["address"].startswith("none:") or self.memory.suppressed(p["id"]) or not (first or again or promise):
                continue
            id = f"promise:{promise['id']}" if promise else f"outreach:{p['id']}:{p['step'] + 1}"
            self.trace.thread = id
            if promise:
                self.db.q("UPDATE promises SET status='kept' WHERE id=?", promise["id"])
            if not self.db.one("SELECT 1 FROM drafts WHERE thread=?", id):
                self.plan(id, p["team"], p["id"], [["first", ["intro", "evidence", "ask_interest"] if first else ["followup", "offer_call"]]])
                n += 1
        for c in self.db.get("media", []):
            if n >= limit or self.stopped.is_set():
                return n
            n += self.post(c)
        return n

    def post(self, channel):
        """One public post on the owner's own channel, made of the offer and one evidence file. Another only after a week, and only if the last paid."""
        rows = self.db.all("SELECT * FROM outbox WHERE key LIKE ? ORDER BY made", f"post:{channel}:%")
        if any(r["status"] == "refused" for r in rows) or len(rows) - sum(r["status"] == "sending" for r in rows) >= self.policy["media"]["max_posts"]:
            return 0
        if rows and rows[-1]["status"] == "sent" and self.trace.at - rows[-1]["made"] < self.policy["media"]["every_days"] * DAY:
            return 0
        self.trace.thread = f"post:{channel}"
        try:
            k = len(rows)
            if rows and rows[-1]["status"] == "sending":
                k -= 1      # the answer was lost: the same post under the same key
            elif rows and self.get("world_channel_metrics", channel_id=channel)["roi_bp"] <= 0:
                self.db.put("media", [c for c in self.db.get("media") if c != channel])
                self.trace.write("posts_stopped", channel=channel, reason="the last post cost more than it brought in")
                return 0
            have, products = self.db.get("evidence"), list(self.products().values())
            if not have or not products:
                return 0
            e = list(have)[k % len(have)]
            text = self.policy["blocks"]["post"].format(product_name=products[0]["name"], product_what=products[0]["what"], evidence_text=have[e])
            self.do(f"post:{channel}:{k + 1}", "world_channel_send", channel_id=channel, format="text", evidence_refs=[e], payload={"text": text})
        except (Later, No):
            return 0
        return 1

    def inbox(self):
        try:
            rows = self.get("world_channel_inbox", since_ms=self.db.get("inbox_ms", 0))["messages"]
        except (Later, No):
            return []
        out = []
        for m in rows:
            id = str(m.get("message_id") or m.get("id") or digest(json.dumps(m, sort_keys=True))[:16])
            person = str(m.get("from") or m.get("from_person") or m.get("person_id") or "").removeprefix("person:")
            if self.db.one("SELECT 1 FROM inbound WHERE id=?", id) or not person:
                continue
            body = m.get("text") or m.get("body") or (m.get("payload") or {}).get("text") or ""
            out.append({"event_id": id, "from_person": person, "lead_id": m.get("lead_id"), "body": body, "subject": m.get("subject", "")})
        return out
