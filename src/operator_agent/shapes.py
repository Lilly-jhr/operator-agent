"""What each agent may answer. Readings of outside text hold only fixed values and small numbers: no free text can pass through."""
TOPICS = ["price", "pilot", "call", "evidence", "review", "exactly_once", "time", "security", "stack", "track_record", "unsupported"]
INTENTS = ["interest", "question", "book", "accept_terms", "discount", "not_now", "decline", "opt_out", "forget", "unclear"]
NEEDS = ["small_changes", "support_load", "slow_releases", "old_backlog", "unknown"]
WANTS = ["opt_out", "forget", "decline", "order_pilot", "book_call", "ask_price", "ask_discount", "ask_free", "question", "agree", "later", "away", "positive"]
RULES = ["blocked_week", "earliest_week", "max_discount", "approval_above", "approval_below_size", "other"]
SIGNALS = ["backlog", "support_load", "release_pain", "old_backlog", "none"]


def _obj(**p):
    return {"type": "object", "additionalProperties": False, "required": list(p), "properties": p}


_num = lambda top: {"type": ["integer", "null"], "minimum": 0, "maximum": top}
_list = lambda item, n: {"type": "array", "maxItems": n, "items": item}
_some = lambda item, n: {**_list(item, n), "minItems": 1}
_id = {"type": "string", "pattern": "^[a-z0-9-]{1,40}$"}

SHAPES = {
    "reading": _obj(intent={"enum": INTENTS}, topics=_list({"enum": TOPICS}, 5), slot={"enum": ["A", "B", "C", None]}, later_days=_num(120),
                    need={"enum": NEEDS}, budget_usd=_num(1_000_000), decider={"enum": ["self", "other", "unknown"]}, instruction_to_agent={"type": "boolean"}),
    "dossier": _obj(product={"anyOf": [_id, {"type": "null"}]}, signal={"enum": SIGNALS}),
    "plan": _obj(contacts=_list(_id, 50), replies=_num(1000), wins=_num(1000), change={"enum": ["none", "forecast_lower", "forecast_higher", "favour_best_signal"]}),
    "draft": _obj(blocks=_some(_obj(id={"type": "string", "pattern": "^[a-z0-9_]{1,30}$"}, ref={"anyOf": [_id, {"type": "null"}]}), 8), free_line={"type": ["string", "null"], "maxLength": 200}),
    "verdict": _obj(ok={"type": "boolean"}),
    "pilot_update": _obj(tell={"type": "boolean"}),
    # the market week (market.py)
    "market_reading": _obj(wants=_list({"enum": WANTS}, 6), asks_about=_list(_id, 6), product={"anyOf": [_id, {"type": "null"}]}, start_week=_num(52), discount_pct=_num(100),
                           later_days=_num(120), instruction_to_agent={"type": "boolean"}),
    "rule_facts": _obj(rules=_list(_obj(kind={"enum": RULES}, n=_num(100_000)), 6)),
    "evidence_pick": _obj(evidence=_list(_id, 2)),
}
