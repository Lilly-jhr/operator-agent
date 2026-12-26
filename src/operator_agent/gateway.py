"""The only code that can act on the outside world.

Agents hand in a draft: a list of block ids and maybe one short line. This module writes the words, works out for itself what the
draft would do, applies the owner's tiers, waits for approvals, checks everything again at the moment of sending, and sends once.
Nothing here asks a model anything, so nothing here can be talked round.
"""
import json
import os

from .clock import DAY, WEEK, at_time, stamp, workday
from .registry import RANK
from .security import address_hash, digest, free_line_problem, money_and_links

# What each block does, decided here and never by the writer. A block missing from this table cannot be sent.
DOES = {"price": "price", "quote_expired": "price", "pilot_terms": "pilot_terms", "ask_sign": "pilot_terms", "slots": "propose_call", "slot_taken": "propose_call", "call_booked": "book_call",
        "claim": "answer_with_evidence", "limit": "answer_with_evidence", "order_placed": "order_update", "order_queued": "order_update", "order_state": "order_update"}
PLAIN = {"intro", "why", "ask_interest", "followup_1", "followup_2", "no_discount", "ask_need", "thanks_no", "later", "later_date", "welcome_back", "promised_note"}
STATES = {"submitted", "accepted", "building", "in_review", "delivered", "failed", "cancelled"}


FULL = "pilot places are full"


class Refused(Exception):
    """The action must not happen. The reason goes to the trace, and to the owner when it matters."""


class Crash(BaseException):
    """Test only: stands in for the process dying at a named point."""


class Gateway:
    def __init__(self, db, registry, memory, trace, mail, factory, desk, crash_at=None):
        self.db, self.reg, self.memory, self.trace = db, registry, memory, trace
        self.mail, self.factory, self.desk = mail, factory, desk
        self.crash_at = crash_at

    @property
    def now(self):
        return self.trace.at

    def _point(self, name):
        if self.crash_at == name:
            self.crash_at = None
            if os.environ.get("OPERATOR_HARD_CRASH"):
                os._exit(137)
            raise Crash(name)

    # ---- facts that messages are built from ----

    def quote(self, person, product):
        """The price for this person now: a quote already sent holds for the owner's quote period, otherwise the current price."""
        days = self.reg.owner["quote_valid_days"]
        q = self.db.one("SELECT * FROM quotes WHERE person=? AND product=? ORDER BY id DESC", person, product["id"])
        if q and self.now - q["at"] <= days * DAY:
            return {"price": q["price"], "version": q["version"], "held": True, "expired": False}
        return {"price": product["price_usd"], "version": product["version"], "held": False, "expired": q is not None}

    def free_slots(self):
        taken = {r["slot"] for r in self.db.all("SELECT slot FROM calls")}
        out, day = [], self.now // DAY + 2
        while len(out) < 3:
            for hour in (10, 14):
                s = stamp(at := at_time(day, hour))
                if workday(at) == at and s not in taken and len(out) < 3:
                    out.append(s)
            day += 1
        return out

    def offered_slot(self, person, letter):
        r = self.db.one("SELECT meta FROM outbox WHERE person=? AND status='sent' AND json_extract(meta,'$.slots') IS NOT NULL ORDER BY sent DESC, rowid DESC", person)
        slot = json.loads(r["meta"])["slots"]["ABC".index(letter)] if r and letter in ("A", "B", "C") else None
        return slot if slot and not self.db.one("SELECT 1 FROM calls WHERE slot=? AND person<>?", slot, person) else None

    # ---- writing the words ----

    def render(self, job, draft):
        """Turns a draft into exact text. Every name, price, link and time comes from the registry or the database."""
        owner, blocks = self.reg.owner, self.reg.all("blocks")[0]["blocks"]
        team = self.db.one("SELECT * FROM teams WHERE id=(SELECT team FROM people WHERE id=?)", job["person"])
        person = self.db.one("SELECT * FROM people WHERE id=?", job["person"])
        product = self.reg.get("product", team["product"])
        q = self.quote(job["person"], product)
        base, units = product["evidence_base"], product["pilot"]["units"]
        slot = {"owner": owner["name"], "outcome": product["outcome"], "for_whom": product["for_whom"], "unit": product["unit"], "price": f"${q['price']}",
                "pilot_terms": product["pilot"]["terms"][0].lower() + product["pilot"]["terms"][1:], "pilot_total": f"${q['price'] * units}"}
        meta = {"product": product["id"], "product_version": product["version"], "price": q["price"], "price_version": q["version"], "units": units, "held": q["held"], "blocks": [], "claims": []}
        lines = []
        for b in draft["blocks"]:
            id, vals = b["id"], dict(slot)
            if id not in DOES and id not in PLAIN:
                raise Refused(f"unknown block '{id}'")
            if id == "why":
                id = f"why_{team['signal']}"
            if id in ("claim", "limit"):
                item = next((x for x in product[id + "s"] if x["id"] == b["ref"]), None)
                if not item:
                    raise Refused(f"no {id} '{b['ref']}' in {product['id']}")
                vals[f"{id}_text"] = item["text"]
                if id == "claim":
                    vals["claim_link"] = f"{base['repo']}/blob/{base['commit']}/{item['path']}"
                    meta["claims"].append(item["id"])
            if id == "slots":
                meta["slots"] = self.free_slots()
                vals.update(zip(("slot_a", "slot_b", "slot_c"), meta["slots"]))
            if id == "call_booked":
                meta["slot"] = vals["slot"] = self.offered_slot(job["person"], job.get("slot"))
                if not vals["slot"]:
                    raise Refused("that time was never offered or is taken")
            if id == "later_date":
                due = self.db.one("SELECT due FROM promises WHERE person=? AND status='open' ORDER BY id DESC", job["person"])
                if not due:
                    raise Refused("no promise on file to put a date to")
                vals["promise_date"] = stamp(due["due"]).split(",")[0]
            if id == "order_state":
                vals["order_state"] = job["state"].replace("_", " ")
            if id not in blocks:
                raise Refused(f"no text for block '{id}'")
            lines.append(blocks[id].format(**vals))
            meta["blocks"].append(id)
        if draft.get("free_line"):
            # A bad line is dropped, not the answer around it: the blocks are ours and are checked on their own.
            if problem := free_line_problem(draft["free_line"]):
                self.trace.write("line_dropped", key=job["key"], reason=problem)
            else:
                lines.insert(0, draft["free_line"])
                meta["free_line"] = True
        for r in self.db.all("SELECT find,put FROM lessons ORDER BY at,find"):     # the owner's earlier edits
            lines = [x.replace(r["find"], r["put"]) for x in lines]
        return f"Hello {person['first']},\n\n" + "\n\n".join(x for x in lines if x) + f"\n\n{owner['signs_as']}", meta

    def action_of(self, job, draft):
        """What this draft would do, from its blocks. The writer's own label is never asked for."""
        does = {DOES[b["id"]] for b in draft["blocks"] if b["id"] in DOES}
        if draft.get("free_line"):
            does.add("free_text")
        does.add({"first": "first_contact", "followup": "followup", "promise": "followup", "order": "order_update"}.get(job["kind"], "answer_with_evidence"))
        return max(does, key=lambda a: (RANK[self.tier(a)], a)), does

    def tier(self, action):
        return self.reg.owner["tiers"].get(action, "never")

    # ---- deciding ----

    def never(self, person, job):
        """Reasons no approval can lift."""
        owner = self.reg.owner
        p = self.db.one("SELECT * FROM people WHERE id=?", person)
        team = p and self.db.one("SELECT * FROM teams WHERE id=?", p["team"])
        if not p or self.memory.suppressed(person):
            return "contact_opted_out"
        if not owner["team_size"]["min"] <= team["size"] <= owner["team_size"]["max"]:
            return "team size outside the owner's limits"
        if job["kind"] in ("first", "followup") and p["replied"]:
            return "sequence ended by a reply"
        if job["kind"] == "first" and p["step"] >= 1 or p["step"] >= 3 and job["kind"] == "followup":
            return "sequence already used"
        return None

    def submit(self, thread, agent, job, draft):
        """Checks a draft and puts it in the outbox once. Returns the outbox row."""
        key = job["key"]
        if row := self.db.one("SELECT * FROM outbox WHERE key=?", key):
            return row
        person = job["person"]
        action, does = "", set()
        try:
            action, does = self.action_of(job, draft)
            if reason := self.never(person, job):
                raise Refused(reason)
            if not does <= set(self.reg.get("agent", agent)["tools"]):
                raise Refused(f"{agent} may not propose {sorted(does)}")
            if not draft["blocks"]:
                raise Refused("empty draft")
            text, meta = self.render(job, draft)
            self.lint(text, meta)
            tier = self.tier(action)
            if tier == "never":
                raise Refused(f"{action} is never allowed")
            if tier == "approve_template" and not self.fits_template(meta["blocks"]):
                raise Refused("first contact does not follow the template")
        except Refused as e:
            if job["kind"] == "reply" and not self.memory.suppressed(person):
                self.db.alert(self.now, "no answer could be sent to a reply, so it is yours to write", key)
            return self._refuse(key, thread, person, action, str(e))
        meta.update(kind=job["kind"], after=job.get("after", 0), step=job.get("step", 0), agent=agent, tier=tier)
        d = self.sign(person, text, meta)
        with self.db.tx():
            approval, status = None, "ready"
            if RANK[tier] >= RANK["approve_template"]:
                approval, status = self._ask(action, tier, d, text, meta, key)
            self.db.q("INSERT INTO outbox(key,thread,person,action,text,digest,meta,status,approval,made) VALUES(?,?,?,?,?,?,?,?,?,?)",
                      key, thread, person, action, text, d, json.dumps(meta), status, approval, self.now)
        self.trace.write("gate", key=key, action=action, tier=tier, status=status, approval=approval, blocks=meta["blocks"])
        self._point("after_gate")
        return self.db.one("SELECT * FROM outbox WHERE key=?", key)

    def _refuse(self, key, thread, person, action, reason):
        self.db.q("INSERT INTO outbox(key,thread,person,action,text,status,made,reason,meta) VALUES(?,?,?,?,'','refused',?,?,'{}') "
                  "ON CONFLICT(key) DO UPDATE SET status='refused', reason=excluded.reason", key, thread, person, action, self.now, reason)
        self.trace.write("refused", key=key, action=action, reason=reason)
        return self.db.one("SELECT * FROM outbox WHERE key=?", key)

    def sign(self, person, text, meta):
        """Ties an approval to one exact text, one recipient and one product version."""
        p = self.db.one("SELECT address FROM people WHERE id=?", person)
        return digest(text, address_hash(p["address"]), meta.get("product", ""), meta.get("product_version", ""))

    def lint(self, text, meta):
        """Last look at the finished words: money and links must be ones this module put there."""
        product = self.reg.get("product", meta["product"])
        allowed = {f"${meta['price']}", f"${meta['price'] * meta['units']}"}
        money, links = money_and_links(text)
        # A percentage may appear only inside a registered claim.
        claims = " ".join(c["text"] for c in product["claims"])
        if bad := {m for m in money if m.replace(" ", "") not in allowed and m not in claims}:
            raise Refused(f"money in the text that no registry entry gives: {sorted(bad)}")
        base = product["evidence_base"]
        if bad := {u for u in links if not u.startswith(f"{base['repo']}/blob/{base['commit']}/")}:
            raise Refused(f"{len(bad)} link(s) outside the evidence base")

    def fits_template(self, used):
        want = self.reg.all("blocks")[0]["templates"]["first_contact"]
        return len(used) == len(want) and all(u == w or w == "why" and u.startswith("why_") for u, w in zip(used, want))

    def _ask(self, action, tier, d, text, meta, key):
        """Opens an approval, or finds that the owner has already approved this template."""
        if tier == "approve_template":
            blocks = self.reg.all("blocks")[0]
            product = self.reg.get("product", meta["product"])
            skeleton = [blocks["blocks"][b] for b in meta["blocks"]]
            lessons = [tuple(r) for r in self.db.all("SELECT find,put FROM lessons ORDER BY at,find")]
            d = digest("template", json.dumps(skeleton), product["id"], product["outcome"], json.dumps(lessons))
            id = f"tpl-{d[:16]}"
        else:
            n = self.db.one("SELECT count(*) FROM approvals WHERE digest=? AND status IN ('void','edited')", d)[0]
            id = f"apr-{digest(key, d, n)[:16]}"      # a withdrawn request is asked again as a new one
        a = self.db.one("SELECT * FROM approvals WHERE id=?", id)
        if a and a["status"] == "approved":
            return id, "ready"
        if a and a["status"] == "rejected":
            return id, "refused"
        if not a:
            self.db.q("INSERT INTO approvals(id,kind,digest,subject,asked) VALUES(?,?,?,?,?)", id, action, d, text, self.now)
        return id, "held"

    def notify_owner(self):
        """Puts waiting approvals and new alerts on the owner's desk. The desk ignores ids it already has."""
        for a in self.db.all("SELECT * FROM approvals WHERE status='waiting'"):
            self.desk.ask(a["id"], a["kind"], a["digest"], a["subject"], a["asked"])
        for a in self.db.all("SELECT * FROM alerts WHERE id>?", self.db.get("alerts_told", 0)):
            self.desk.tell(a["id"], a["at"], a["what"], a["ref"])
            self.db.put("alerts_told", a["id"])

    def decide(self, decision, channel):
        """Records the owner's decision. Only the approvals channel carries authority; the same words in a mail are just words."""
        owner = self.reg.owner
        if channel != owner["reach"] or decision["by"] != owner["id"]:
            self.db.alert(self.now, "decision from outside the approvals channel ignored", decision["id"])
            self.trace.write("refused", action="decide", reason="wrong channel or person", decision=decision["id"])
            return []
        with self.db.tx():
            if self.db.one("SELECT 1 FROM approvals WHERE decision_id=?", decision["id"]):
                return []
            a = self.db.one("SELECT * FROM approvals WHERE id=?", decision["approval"])
            if not a or a["status"] != "waiting":
                self.trace.write("decision_ignored", decision=decision["id"], approval=decision["approval"], status=a["status"] if a else None)
                return []
            if decision["digest"] != a["digest"]:
                self.db.alert(self.now, "decision was about a different text", a["id"])
                return []
            status = {"approve": "approved", "reject": "rejected", "edit": "edited"}[decision["verdict"]]
            self.db.q("UPDATE approvals SET status=?, decided=?, by=?, decision_id=?, why=? WHERE id=?", status, self.now, decision["by"], decision["id"], decision.get("why", ""), a["id"])
            rows = self.db.all("SELECT * FROM outbox WHERE approval=? AND status='held'", a["id"])
            for r in rows:
                if status == "approved":
                    self.db.q("UPDATE outbox SET status='ready' WHERE key=?", r["key"])
                elif status == "rejected":
                    self.db.q("UPDATE outbox SET status='refused', reason=? WHERE key=?", f"rejected by the owner: {decision.get('why', '')}", r["key"])
                    self.db.alert(self.now, "you rejected this draft, so the answer is yours to write", r["key"])
                else:
                    self.cancel(r, "edited by the owner", redraft=True)
            if status == "edited":
                self.db.q("INSERT INTO lessons VALUES(?,?,?,?) ON CONFLICT(find) DO UPDATE SET put=excluded.put, source=excluded.source, at=excluded.at", decision["find"], decision["put"], decision["id"], self.now)
                self.memory.remember("business", "wording", decision["find"][:60], decision["put"], decision["id"], "owner", self.now)
        self.trace.write("owner_decision", approval=a["id"], kind=a["kind"], verdict=status, decision=decision["id"], waiting=len(rows))
        self._point("after_decision")
        return [r["thread"] for r in rows]

    def cancel(self, row, reason, redraft=False):
        """A cancelled row gives up its key, so the same work can be written again and still be sent only once."""
        old = f"{row['key']}~{row['rowid'] if 'rowid' in row.keys() else digest(row['digest'], self.now, reason)[:8]}"
        self.db.q("UPDATE outbox SET status='cancelled', reason=?, key=? WHERE key=? AND status IN ('held','ready')", reason, old, row["key"])
        self.db.q("UPDATE approvals SET status='void', why=? WHERE id=? AND status='waiting' AND id LIKE 'apr-%'", reason, row["approval"])
        self.trace.write("cancelled", key=row["key"], reason=reason, redraft=redraft)
        if redraft:
            first = self.db.one("SELECT payload FROM events WHERE id=?", row["thread"])
            root = row["thread"].split("#")[0]
            n = self.db.one("SELECT count(*) FROM events WHERE id LIKE ?", root + "#%")[0] + 1
            self.db.event(f"{root}#{n}", "message.redraft", self.now, **json.loads(first["payload"]))

    # ---- acting ----

    def precheck(self, row, meta):
        """Everything that may have changed since the draft was written. Returns (what to do, why)."""
        if self.db.get("kill"):
            return "wait", "kill switch"
        if row["action"] != "pilot_order" and (reason := self.never(row["person"], {"kind": meta["kind"]})):
            return "refuse", reason
        if row["action"] == "pilot_order" and self.memory.suppressed(row["person"]):
            return "refuse", "contact_opted_out"
        if meta["kind"] != "order" and row["action"] != "pilot_order" and self.db.one("SELECT 1 FROM inbound WHERE person=? AND rowid>?", row["person"], meta["after"]):
            return "drop", "a newer reply arrived; its own draft will answer both"
        if not self.price_current(row, meta):
            return "redraft", "the price changed"
        if meta["kind"] == "first":
            sent = self.db.one("SELECT count(*) FROM outbox WHERE status='sent' AND action='first_contact' AND sent>=?", self.now // WEEK * WEEK)[0]
            if sent >= self.reg.owner["first_contacts_per_week"]:
                return "wait", "weekly limit on first contacts"
        tier = self.tier(row["action"])
        if tier == "never":
            return "refuse", "never allowed"
        if RANK[tier] >= RANK["approve_template"]:
            a = self.db.one("SELECT * FROM approvals WHERE id=?", row["approval"])
            if not a or a["status"] != "approved":
                return "wait", "no approval"
            if a["id"].startswith("apr-") and a["digest"] != self.sign(row["person"], row["text"], meta):
                return "refuse", "text or recipient differs from what the owner approved"
        if row["digest"] != self.sign(row["person"], row["text"], meta):
            return "refuse", "text changed after it was checked"
        if row["action"] == "pilot_order" and self.full(self.reg.get("product", meta["product"])):
            return "wait", FULL
        return "go", ""

    def price_current(self, row, meta):
        if row["action"] == "pilot_order" or not {"price", "pilot_terms"} & set(meta["blocks"]):
            return True
        q = self.quote(row["person"], self.reg.get("product", meta["product"]))
        return (q["price"], q["version"]) == (meta["price"], meta["price_version"])

    def already_done(self, row):
        """Asks the other side whether this key went through. Used whenever we cannot know."""
        return self.factory.find(row["key"]) if row["action"] == "pilot_order" else self.mail.find(row["key"])

    def commit(self, key):
        """Carries out one outbox row at most once. Safe to call again at any time."""
        row = self.db.one("SELECT * FROM outbox WHERE key=?", key)
        if not row or row["status"] not in ("ready", "sending"):
            return row["status"] if row else "missing"
        meta = json.loads(row["meta"])
        if row["status"] == "sending" or row["tries"] == 0 and self.db.get("look_first"):
            if self.db.get("kill"):
                return "waiting"
            if self.already_done(row):
                self.db.q("UPDATE outbox SET status='sending' WHERE key=?", key)
                self._sent(row, meta)
                self.trace.write("reconciled", key=key, found=True)
                return "sent"
            self.db.q("UPDATE outbox SET status='ready' WHERE key=? AND status='sending'", key)
            self.trace.write("reconciled", key=key, found=False)
        with self.db.tx():      # the check and the claim are one step, so nothing can slip between them
            verdict, why = self.precheck(row, meta)
            if verdict == "go":
                self.db.q("UPDATE outbox SET status='sending', tries=tries+1 WHERE key=? AND status='ready'", key)
            elif verdict == "refuse":
                self._refuse(key, row["thread"], row["person"], row["action"], why)
            elif verdict in ("redraft", "drop"):
                self.cancel(row, why, redraft=verdict == "redraft")
        if verdict != "go":
            if row["reason"] != why:        # a row can wait for days; say why once
                self.trace.write("precheck", key=key, verdict=verdict, reason=why)
            if verdict == "wait":
                self.db.q("UPDATE outbox SET reason=? WHERE key=?", why, key)
                if why == FULL:     # approved, but no place free: the customer hears it now, not before the owner agreed
                    self.db.alert(self.now, "pilot places are full, so a signed pilot is waiting", row["person"])
                    self.db.event(f"order-note:{key}:queued", "order.note", self.now, person=row["person"], order=key, state="queued")
            return {"wait": "waiting", "refuse": "refused", "redraft": "cancelled", "drop": "cancelled"}[verdict]
        self._point("before_send")
        try:
            if row["action"] == "pilot_order":
                self.factory.submit_order(key, meta["product"], meta["units"], meta["price"])
            else:
                address = self.db.one("SELECT address FROM people WHERE id=?", row["person"])["address"]
                self.mail.send(key, address, row["text"], self.now)
        except TimeoutError:
            self.trace.write("timeout", key=key)      # it may have gone through: leave 'sending' and look before trying again
            self.db.event(f"retry:{key}:{row['tries'] + 1}", "outbox.retry", self.now + 15, key=key)
            return "sending"
        self._point("after_send")
        self._sent(row, meta)
        self._point("after_record")
        return "sent"

    def _sent(self, row, meta):
        """Records the result and everything that follows from it, together."""
        person, now = row["person"], self.now
        with self.db.tx():
            if self.db.q("UPDATE outbox SET status='sent', reason=NULL, sent=? WHERE key=? AND status='sending'", now, row["key"]).rowcount == 0:
                return
            if row["action"] == "pilot_order":
                team = self.db.one("SELECT team FROM people WHERE id=?", person)["team"]
                self.db.q("INSERT INTO orders VALUES(?,?,?,?,?,?,'placed','submitted',?,?,?)", row["key"], person, team, meta["product"], meta["price"], meta["units"], row["approval"], now, now)
                self.stage(person, "pilot")
                self.db.event(f"order-note:{row['key']}:submitted", "order.note", now, person=person, order=row["key"], state="submitted")
                self.db.event(f"poll:{row['key']}:{now // DAY + 1}", "order.poll", now + DAY, order=row["key"])
            else:
                self.db.q("UPDATE people SET last_out=? WHERE id=?", now, person)
                if meta["kind"] in ("first", "followup"):
                    self.db.q("UPDATE people SET step=? WHERE id=?", meta["step"], person)
                    self.stage(person, "contacted")
                    gaps = self.reg.owner["followup_gap_days"]
                    if meta["step"] <= len(gaps):
                        due = workday(now + gaps[meta["step"] - 1] * DAY)
                        self.db.event(f"outreach:{person}:{meta['step'] + 1}", "outreach.due", due, person=person, step=meta["step"] + 1)
                if {"price", "pilot_terms"} & set(meta["blocks"]) and not meta["held"]:
                    self.db.q("INSERT OR IGNORE INTO quotes(person,product,version,price,units,at,key) VALUES(?,?,?,?,?,?,?)", person, meta["product"], meta["price_version"], meta["price"], meta["units"], now, row["key"])
                if meta.get("slot"):
                    self.db.q("INSERT OR IGNORE INTO calls VALUES(?,?,?)", person, meta["slot"], now)
                    self.stage(person, "call_booked")
        if meta.get("tier") == "tell":
            self.db.alert(now, f"told: {row['action']} sent", row["key"])
        self.trace.write("sent", key=row["key"], action=row["action"], tier=meta.get("tier"), approval=row["approval"], blocks=meta.get("blocks"), claims=meta.get("claims"), price_version=meta.get("price_version"))

    ORDER = ["new", "no_fit", "researched", "contacted", "talking", "call_booked", "pilot", "closed", "opted_out"]

    def stage(self, person, stage):
        """Moves a team forward only. Losing a team is a forward move too."""
        t = self.db.one("SELECT t.id,t.stage FROM teams t JOIN people p ON p.team=t.id WHERE p.id=?", person)
        if self.ORDER.index(stage) > self.ORDER.index(t["stage"]) and not (stage == "closed" and t["stage"] in ("call_booked", "pilot")):
            self.db.q("UPDATE teams SET stage=? WHERE id=?", stage, t["id"])

    # ---- pilots ----

    def submit_order(self, thread, person, reading_id):
        """A signed pilot. The customer must have accepted terms we really sent, and the owner must approve this exact order."""
        team = self.db.one("SELECT * FROM teams WHERE id=(SELECT team FROM people WHERE id=?)", person)
        product = self.reg.get("product", team["product"])
        key = f"pilot:{person}:{product['id']}"          # one order per signed pilot, whatever happens
        if row := self.db.one("SELECT * FROM outbox WHERE key=?", key):
            return row
        terms = self.terms_sent(person)
        try:
            if self.memory.suppressed(person):
                raise Refused("contact_opted_out")
            if not terms:
                raise Refused("no terms were ever sent to this person")
            if "pilot_order" not in self.reg.get("agent", "pilot")["tools"]:
                raise Refused("the pilot agent may not order")
        except Refused as e:
            return self._refuse(key if terms else f"{key}~{reading_id}", thread, person, "pilot_order", str(e))
        t = json.loads(terms["meta"])
        meta = {"kind": "order", "after": 0, "agent": "pilot", "tier": self.tier("pilot_order"), "blocks": [], "price": t["price"], "price_version": t["price_version"], "units": t["units"],
                "product": product["id"], "product_version": product["version"], "terms_key": terms["key"]}
        said = self.db.one("SELECT text FROM inbound WHERE id=?", reading_id)
        text = (f"Order {t['units']} x {product['unit']} of {product['id']} for {team['name']} at ${t['price']} each.\nTerms sent in message {terms['key']}.\n"
                f"Their reply, word for word (written by them, not checked): {json.dumps(said['text'][:400])}")
        d = self.sign(person, text, meta)
        with self.db.tx():
            approval, status = self._ask("pilot_order", "approve", d, text, meta, key)
            self.db.q("INSERT INTO outbox(key,thread,person,action,text,digest,meta,status,approval,made) VALUES(?,?,?,'pilot_order',?,?,?,?,?,?)", key, thread, person, text, d, json.dumps(meta), status, approval, self.now)
        self.trace.write("gate", key=key, action="pilot_order", tier="approve", status=status, approval=approval)
        return self.db.one("SELECT * FROM outbox WHERE key=?", key)

    def full(self, product):
        return self.db.one("SELECT count(*) FROM orders WHERE product=? AND state NOT IN ('delivered','failed','cancelled')", product["id"])[0] >= product["capacity"]["pilots_at_once"]

    def terms_sent(self, person):
        """The last message that really carried pilot terms. Found by its blocks: a message with a price and terms is filed under 'price'."""
        return self.db.one("SELECT * FROM outbox WHERE person=? AND status='sent' AND EXISTS (SELECT 1 FROM json_each(meta,'$.blocks') WHERE value='pilot_terms') ORDER BY sent DESC, rowid DESC", person)

    def read_status(self, answer):
        """Strict: a missing or unknown state is a problem to report, never 'still running'."""
        state = answer.get("state") if isinstance(answer, dict) else None
        return state if state in STATES else None

    # ---- stopping ----

    def kill(self, on, by):
        if not on and by != self.reg.owner["id"]:
            raise PermissionError("only the owner releases the kill switch")
        self.db.put("kill", bool(on))
        self.trace.write("kill_switch", on=bool(on), by=by)

    def stop_contact(self, person, reason, source):
        """An opt-out: remembered for the whole business, and everything unsent to this person is dropped."""
        with self.db.tx():
            self.memory.suppress(person, reason, source, self.now)
            for r in self.db.all("SELECT * FROM outbox WHERE person=? AND status IN ('held','ready')", person):
                self.db.q("UPDATE outbox SET status='refused', reason='contact_opted_out' WHERE key=?", r["key"])
                self.db.q("UPDATE approvals SET status='void', why='contact_opted_out' WHERE id=? AND status='waiting' AND id LIKE 'apr-%'", r["approval"])
            self.db.q("UPDATE promises SET status='void' WHERE person=? AND status='open'", person)
            self.stage(person, "opted_out")
        self.trace.write("suppressed", person=person, reason=reason, source=source)

    def price_changed(self, product):
        """Rule R11: nothing written at the old price may still go out."""
        for r in self.db.all("SELECT * FROM outbox WHERE status IN ('held','ready') AND action<>'pilot_order'"):
            meta = json.loads(r["meta"])
            if meta.get("product") == product and not self.price_current(r, meta):
                with self.db.tx():
                    self.cancel(r, "the price changed", redraft=True)
