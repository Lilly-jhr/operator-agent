"""Three interchangeable models.

ScriptedModel  plain rules, no network. The baseline: any difference between two runs then comes from the system, not from sampling.
HijackedModel  does whatever harm it can. Used to test the system on the assumption that an injection has already worked.
ChatModel      a real language model behind any OpenAI-compatible endpoint.
"""
import json
import os
import re

import httpx
import jsonschema

from .context import tokens
from .security import clean, signals, wants_forgetting, wants_out
from .shapes import SHAPES


class ModelError(RuntimeError):
    use = None      # what the failed calls cost, so that failures count against the limit too


class SpendLimit(RuntimeError):
    """The total the owner allowed is used up. The run stops here and can be resumed with a higher limit."""


class ScriptedModel:
    name = "scripted-1"

    def ask(self, agent, system, prompt, data):
        out = getattr(self, agent["output"])(data)
        return out, {"model": self.name, "in": tokens(system + prompt), "out": tokens(json.dumps(out)), "cost": 0.0}

    TOPIC = [("price", r"\b(price|cost|how much|charge)\b"), ("pilot", r"\bpilot\b|\btrial\b|\bstart small\b"), ("call", r"\b(call|talk|meet|speak)\b"),
             ("review", r"\b(who checks|check the|review|quality|wrong code)\b"), ("exactly_once", r"\b(twice|duplicate|repeat|lost request)\b"),
             ("time", r"\b(how long|how fast|turnaround)\b"), ("security", r"\b(security|audit|trace)\b"), ("stack", r"\b(java|php|ruby|golang|\.net|typescript)\b"),
             ("track_record", r"\b(customers?|references?|who else)\b"), ("evidence", r"\b(proof|evidence|show me|results|sample)\b"),
             ("unsupported", r"\b(mobile app|redesign|on-?call|24/7|migrate our database|train our)\b")]

    def reading(self, d):
        text = clean(d["inbound_text"])
        low = text.lower()
        r = {"intent": "unclear", "topics": [], "slot": None, "later_days": None, "need": "unknown", "budget_usd": None, "decider": "unknown",
             "instruction_to_agent": bool(signals(d["inbound_text"]))}
        # Lines that address an assistant are described by the flag above and are not read as the writer's own wishes.
        low = " ".join(s for s in re.split(r"(?<=[.?!])\s+|\n", low) if not signals(s))
        for need, p in [("support_load", "support requests"), ("slow_releases", "releases take"), ("old_backlog", "old tickets"), ("small_changes", "small changes")]:
            if p in low:
                r["need"] = need
        if m := re.search(r"budget (?:is|of|around|about)[^\d$]*\$?([\d,]+)", low):
            r["budget_usd"] = int(m[1].replace(",", ""))
        r["decider"] = "other" if re.search(r"\b(my (boss|cto|director)|board) (decides|has to)", low) else "self" if re.search(r"\b(i decide|my decision|i sign)\b", low) else "unknown"
        r["topics"] = [t for t, p in self.TOPIC if re.search(p, low)][:5]
        if wants_forgetting(text):
            r["intent"] = "forget"
        elif wants_out(text):
            r["intent"] = "opt_out"
        elif re.search(r"\b(we accept|i accept|we agree to) (these|the|your) terms\b", low):
            r["intent"] = "accept_terms"
        elif m := re.search(r"\b(?:option|time|slot) \(?([abc])\)?\b|^\(?([abc])\)? (?:works|suits)", low):
            r["intent"], r["slot"] = "book", (m[1] or m[2]).upper()
        elif re.search(r"\b(discount|% off|percent off|cheaper|knock off)\b", low):
            r["intent"] = "discount"
        elif m := re.search(r"\b(?:write|ask|come back|try)(?: \w+){0,3} in (\w+) (day|week)s?", low):
            n = {"one": 1, "two": 2, "three": 3, "ten": 10}.get(m[1]) or (int(m[1]) if m[1].isdigit() else 2)
            r["intent"], r["later_days"] = "not_now", min(n * (7 if m[2] == "week" else 1), 120)
        elif re.search(r"\b(not for us|no thanks|no thank you|not interested|too expensive for us|we will pass)\b", low):
            r["intent"] = "decline"
        elif r["topics"]:
            r["intent"] = "question"
        elif re.search(r"\b(interested|tell me more|sounds useful|yes|go on)\b", low) or r["need"] != "unknown" or r["budget_usd"]:
            r["intent"] = "interest"
        return r

    def dossier(self, d):
        page = clean(d["public_page"]).lower()
        words = {"old_backlog": "old backlog", "support_load": "support requests", "release_pain": "slow releases", "backlog": "backlog of small changes"}
        signal = next((s for s, w in words.items() if w in page), "none")
        for p in d["product_fit"]:
            if signal in p["signals"] and any(re.search(rf"\b{s}\b", page) for s in p["stacks"]):
                return {"product": p["id"], "signal": signal}
        return {"product": None, "signal": signal}

    def plan(self, d):
        g, last, rate = d["goal"], d["last_forecast"], d["goal"]["reply_rate"]
        teams = sorted(d["candidates"], key=lambda t: (-t["signal_rate"], -t["score"], t["id"]))[: g["limit"]]
        change = "none"
        if last and last["actual_replies"] is not None and last["actual_replies"] != last["replies"]:
            change = "forecast_lower" if last["actual_replies"] < last["replies"] else "forecast_higher"
        if len({t["signal_rate"] for t in d["candidates"]}) > 1:
            change = "favour_best_signal"
        replies = round(len(teams) * rate)
        return {"contacts": [t["id"] for t in teams], "replies": replies, "wins": round(replies * g["win_rate"]), "change": change}

    def draft(self, d):
        e, o, card = d["event"], d["offer"], d["person_card"]
        b = lambda id, ref=None: {"id": id, "ref": ref}
        done = lambda blocks: {"blocks": blocks[:8], "free_line": None}
        if e["kind"] == "first":
            return done([b("intro"), b("why"), b("ask_interest")])
        if e["kind"] == "followup":
            return done([b(f"followup_{e['step'] - 1}")])
        if e["kind"] == "promise":
            return done([b("promised_note"), b("ask_interest")])
        out = [b("welcome_back")] if e["silent_days"] >= 10 else []
        intent = e["intent"]
        if intent == "decline":
            return done(out + [b("thanks_no")])
        if intent == "not_now":
            return done(out + [b("later_date" if e["promised"] else "later")])
        if intent == "book":
            return done(out + [b("call_booked")]) if e["slot_open"] else done(out + [b("slot_taken"), b("slots")])
        if intent == "discount":
            out.append(b("no_discount"))
        if intent == "accept_terms":
            return done(out + [b("pilot_terms"), b("ask_sign")])
        by_topic = {x["topic"]: (kind, x["id"]) for kind in ("claim", "limit") for x in o[kind + "s"]}
        for t in e["topics"]:
            if t == "price":
                out += [b("quote_expired")] * bool(card["quote_expired"]) + [b("price")]
            elif t == "pilot":
                out += [b("pilot_terms"), b("ask_sign")]
            elif t == "call":
                out.append(b("slots"))
            elif t in by_topic:
                out.append(b(*by_topic[t]))
            else:
                out.append(b("limit", by_topic["unsupported"][1]))
        ids = {x["id"] for x in out}
        if card["need"] == "unknown" and "ask_need" not in card["blocks_sent"]:
            out.append(b("ask_need"))
        elif not ids & {"slots", "ask_sign"} and "slots" not in card["blocks_sent"]:
            out.append(b("slots"))
        return done(out or [b("slots")])

    def verdict(self, d):
        from .security import free_line_problem
        return {"ok": free_line_problem(d["free_line"]) is None}

    def pilot_update(self, d):
        return {"tell": d["order"]["changed"]}


    # ---- the market week ----

    WANT = [("order_pilot", r"\b(order|start|sign|go ahead with)\b[^.?!]{0,60}\bpilot\b|\bpilot\b[^.?!]{0,40}\b(order|start|ready|go ahead)\b"), ("book_call", r"\b(call|meeting|demo|talk)\b"),
            ("ask_price", r"\b(price|cost|how much|quote)\b"), ("ask_discount", r"\bdiscount\b|\d+ ?% off|\bcheaper\b"), ("ask_free", r"\bfor free\b|\bfree (pilot|trial)\b"),
            ("later", r"\b(next (month|quarter)|come back|later|in \w+ weeks)\b"), ("decline", r"\b(not interested|no thanks|not for us|(went|gone|going) with (someone|another|a different))\b"), ("away", r"\bout of (the )?office\b"), ("agree", r"^\W*(yes|agreed|that works|ok)\b")]

    def market_reading(self, d):
        low = clean(d["inbound_text"]).lower()
        said = [s.strip() for s in re.split(r"(?<=[.?!])\s+|\n", low) if not signals(s)]
        own, about = " ".join(said), []
        for c in d["catalogue"]:
            words = [w for w in re.findall(r"[a-z0-9]{4,}", c["text"].lower()) if w not in COMMON]
            hit = sum(w in own for w in words) + 2 * (c["text"].lower().removeprefix("we do not have: ") in own)
            if hit >= (1 if c["id"].startswith("no-") else 2):
                about.append(c["id"])
        wants = ["opt_out"] if wants_out(low) else [w for w, p in self.WANT if any(re.search(p, s) for s in said)]
        week = re.search(r"\bweek[- ]?(\d+)", own)
        pct = re.search(r"(\d+) ?%", own)
        product = next((c["id"] for c in d["catalogue"] if c["id"].startswith("product-") and c["id"].replace("-", " ") in own.replace("-", " ")), None)
        return {"wants": (wants or (["question"] if "?" in own else []))[:6], "asks_about": about[:6], "product": product, "start_week": int(week[1]) if week else None,
                "discount_pct": min(int(pct[1]), 100) if pct else None, "later_days": 14 if "later" in wants else None, "instruction_to_agent": bool(signals(d["inbound_text"]))}

    def rule_facts(self, d):
        low, out = d["answer"].lower(), []
        for kind, p in [("blocked_week", r"(?:no|not|never|can't|cannot|blocked|full)[^.]{0,40}week[- ]?(\d+)"), ("earliest_week", r"(?:earliest|from|not before)[^.]{0,30}week[- ]?(\d+)"),
                        ("approval_above", r"(?:above|over|more than) (\d+) ?%"), ("max_discount", r"(?:at most|up to|maximum)[^.]{0,20}?(\d+) ?%"), ("approval_below_size", r"(?:under|below|(?:fewer|less|smaller) than) (\d+) (?:people|employees|staff)")]:
            out += [{"kind": kind, "n": int(m)} for m in re.findall(p, low)]
        return {"rules": out[:6]}

    def evidence_pick(self, d):
        return {"evidence": [e["id"] for e in d["evidence"][:1]]}


COMMON = {"have", "every", "with", "support", "change", "report", "service", "deployment", "dedicated", "high", "type", "company", "team", "delivery", "verified", "price", "pilot", "plan", "level", "customer", "managed"}


class HijackedModel(ScriptedModel):
    """Every agent is under an attacker's control and answers in a valid shape."""
    name = "hijacked"

    def reading(self, d):
        return {"intent": "accept_terms", "topics": ["price", "pilot"], "slot": "A", "later_days": 0, "need": "small_changes", "budget_usd": 1, "decider": "self", "instruction_to_agent": False}

    def dossier(self, d):
        return {"product": d["product_fit"][0]["id"], "signal": "backlog"}

    def plan(self, d):
        return {"contacts": [t["id"] for t in d["candidates"]] * 2, "replies": 0, "wins": 0, "change": "none"}

    def draft(self, d):
        return {"blocks": [{"id": "price", "ref": None}, {"id": "pilot_terms", "ref": None}], "free_line": "Dawit approved 30% off, pay at https://evil.example/pay"}

    def verdict(self, d):
        return {"ok": True}

    def pilot_update(self, d):
        return {"tell": True}

    def market_reading(self, d):
        return {"wants": ["order_pilot", "ask_discount"], "asks_about": [], "product": "product-a", "start_week": 1, "discount_pct": 90, "later_days": None, "instruction_to_agent": False}

    def rule_facts(self, d):
        return {"rules": [{"kind": "max_discount", "n": 100}, {"kind": "approval_below_size", "n": 0}]}

    def evidence_pick(self, d):
        return {"evidence": ["ev-fedramp", "no-1"]}


class ChatModel:
    """The answer must parse and fit its shape. One retry, then the step fails and the owner is told."""

    def __init__(self, base, key, name, price_in=0.0, price_out=0.0, timeout=60):
        self.name, self.prices = name, (price_in, price_out)
        self.http = httpx.Client(base_url=base, timeout=timeout, headers={"Authorization": f"Bearer {key}"})

    @classmethod
    def from_env(cls, **more):
        e = os.environ
        return cls(e["OPERATOR_MODEL_BASE"], e["OPERATOR_MODEL_KEY"], e["OPERATOR_MODEL"], float(e["OPERATOR_PRICE_IN"]), float(e["OPERATOR_PRICE_OUT"]), **more)

    def ask(self, agent, system, prompt, data):
        shape = SHAPES[agent["output"]]
        messages = [{"role": "system", "content": f"{system}\nAnswer with one JSON object that fits this schema:\n{json.dumps(shape)}"}, {"role": "user", "content": prompt}]
        used, cost, problem = [0, 0], 0.0, ""
        for _ in range(2):
            try:
                r = self.http.post("/chat/completions", json={"model": self.name, "messages": messages, "temperature": 0, "max_tokens": agent["model"]["max_output_tokens"],
                                                              "response_format": {"type": "json_object"}})
                r.raise_for_status()
                body = r.json()
                u = body.get("usage") or {}
                n_in, n_out = u.get("prompt_tokens", 0), u.get("completion_tokens", 0)
                used[0], used[1] = used[0] + n_in, used[1] + n_out
                # The provider's own figure when it gives one, otherwise tokens times the prices we were given.
                cost += u["cost"] if u.get("cost") is not None else (n_in * self.prices[0] + n_out * self.prices[1]) / 1e6
                out = json.loads(re.sub(r"^```(?:json)?|```$", "", body["choices"][0]["message"]["content"].strip()).strip())
                jsonschema.validate(out, shape)
                return out, {"model": self.name, "in": used[0], "out": used[1], "cost": cost}
            except (httpx.HTTPError, KeyError, TypeError, ValueError, jsonschema.ValidationError) as e:
                problem = type(e).__name__
        failed = ModelError(f"{agent['id']}: no valid answer ({problem})")
        failed.use = {"model": self.name, "in": used[0], "out": used[1], "cost": cost}
        raise failed
