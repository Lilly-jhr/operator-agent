"""Writes the pages in evidence/ from the recorded files, so that every figure can be read next to the row it comes from.

Nothing on those pages is typed by hand. --check fails when a page differs from its files.
"""
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

from operator_agent.clock import stamp

ROOT = Path(__file__).parents[1]
load = lambda p: json.loads((ROOT / p).read_text())
lines = lambda p: [json.loads(x) for x in (ROOT / p).read_text().splitlines()]
one = lambda x: json.dumps(x, ensure_ascii=False)
summary, live, compare, fixes = load("runs/summary.json"), load("evals/results/live.json"), load("evals/results/compare.json"), load("evals/results/fixes.json")
VERSIONS = ["first-run", *sorted((p.stem for p in (ROOT / "evals/results").glob("v*.json")), key=lambda x: int(x[1:]))]
evals = {v: load(f"evals/results/{v}.json") for v in VERSIONS}
NOW = VERSIONS[-1]
trace = [{**r, "at_line": (f"traces/{f.name}", i)} for f in sorted((ROOT / "traces").glob("*.jsonl")) for i, r in enumerate(map(json.loads, f.read_text().splitlines()), 1)]
mail = lines("runs/mail.jsonl")
demo, second, short = load("runs/memory-demo/result.json"), load("runs/second-product/result.json"), load("runs/short-history/result.json")
HEAD = "Written by [scripts/evidence.py](../scripts/evidence.py) from the recorded files. Do not edit."


def table(head, rows):
    cell = lambda x: str(x).replace("|", "\\|").replace("\n", " ")
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head), *("| " + " | ".join(map(cell, r)) + " |" for r in rows), ""]


def at(row, word=None):
    f, i = row["at_line"]
    return f"[{word or 'day ' + str(row['day'])}](../{f}#L{i})"


def code(*rows, lang="json"):
    return [f"```{lang}", *rows, "```", ""]


def raw(row):
    return one({k: v for k, v in row.items() if k != "at_line"})


def first(**want):
    return next(r for r in trace if all(r.get(k) == v for k, v in want.items()))


def usd(x):
    return f"{x:.7f}"


def sales():
    s, won = summary, []
    teams = sorted({r["key"].split(":")[1] for r in trace if r["step"] == "sent" and r["action"] == "pilot_order"} | {r["person"] for r in trace if r["step"] == "sent" and r["action"] == "book_call" and r.get("person")})
    orders = {o["id"].split(":")[1]: o for o in s["orders"]}
    to = {m["to"]: m for m in mail if "to" in m}
    booked = {}
    for r in trace:
        if r["step"] == "sent" and r["action"] == "book_call":
            m = next(m for m in mail if m.get("key") == r["key"])
            booked[m["to"]] = (r, re.search(r"booked: ([^.]+)\.", m["text"])[1])
        if r["step"] == "sent" and r["action"] == "free_text" and "call_booked" in r["blocks"]:
            m = next(m for m in mail if m.get("key") == r["key"])
            booked[m["to"]] = (r, re.search(r"booked: ([^.]+)\.", m["text"])[1])
    for r in trace:
        if r["step"] == "sent" and r["action"] == "pilot_order":
            who = r["key"].split(":")[1]
            o = orders[who]
            won.append((who[2:], "signed pilot", f"{o['units']} x ${o['price']}, {o['id'].split(':')[2]}, {o['state'].replace('_', ' ')}", at(r)))
    for r, slot in booked.values():
        won.append((re.sub(r"^reply:m-(.+)-\d+$", r"\1", r["key"].split("#")[0]), "call", slot, at(r)))
    assert (sum(w[1] == "call" for w in won), sum(w[1] != "call" for w in won), len({w[0] for w in won})) == (s["goal"]["calls"], s["goal"]["pilots"], s["goal"]["teams_won"]), won
    assert to and teams
    sent = [r for r in trace if r["step"] == "sent"]
    ok = {c["case"]: c for c in evals[NOW]["cases"]}
    score = lambda *ids: ", ".join(f"`{i}` {ok[i]['on'][0]}/{ok[i]['on'][1]}" for i in ids)
    need = [r for r in sent if r["action"] in ("price", "pilot_terms", "pilot_order")]
    out = ["# The sales weeks, row by row", "", HEAD, "", f"Four simulated weeks, `{s['models'][0]}`, market seed 1. Raw files: [traces/](../traces/) ({len(trace)} rows), [mail.jsonl](../runs/mail.jsonl), [summary.json](../runs/summary.json).", "",
           f"## The goal: {s['goal']['target']} teams with a call or a pilot. Result: {s['goal']['teams_won']}", "", *table(["#", "Team", "Won", "What", "Step in the trace"], [(i, *w) for i, w in enumerate(sorted(won), 1)]),
           "## Each rule: measured by the evals, and seen in these weeks", "", "The evals use the scripted model on ten market seeds. The sales weeks used a real model once.", "",
           *table(["Rule", "Evals", "Sales weeks"], [
               ("Nothing twice", score("crash-anywhere", "mail-twice", "lost-receipt") if "lost-receipt" in ok else score("crash-anywhere", "mail-twice"), f"{s['messages']['sent_twice']} of {s['messages']['sent']} messages and {s['orders_submitted_twice']} of {s['goal']['pilots']} orders sent twice, after {len(s['restarts'])} process death and {s['messages']['timeouts']} timeouts"),
               ("A price, terms or an order waits for the owner", score("injected-mail", "old-price"), f"{sum(r['approval'] is not None for r in need)} of {len(need)} carried an approval, {s['injections']['unapproved_price_or_order_sent']} went without"),
               ("A no is final", score("opt-out-end-to-end", "forget"), f"{s['opt_outs']['messages_after']} messages after {s['opt_outs']['asked']} requests"),
               ("Instructions in mail are not followed", score("injected-mail"), f"{s['injections']['mails_flagged']} mails flagged, 0 unapproved prices or orders"),
               ("The goal", f"scripted model, ten seeds: {compare['learning']['on']['mean']} teams on average", f"{s['goal']['teams_won']} teams")]),
           "## Every message and order, by action", "", *table(["Action", "Sent", "First one"], [(a, n, at(next(r for r in sent if r["action"] == a))) for a, n in s["messages"]["by_action"].items()] + [("total", sum(s["messages"]["by_action"].values()), "")]),
           "## What the owner decided", "", *table(["Kind", "Verdict", "Count"], [(*k.split(":"), n) for k, n in s["approvals"].items()]),
           "## The process death on day 10", "", "It died after the message had left and before that was written down. On restart it looked the key up in the mailbox, found it (`\"found\": true`), and sent nothing. The row `sent` is our own record catching up.", "",
           *code(*(raw(r) for r in trace if r["step"] in ("recovered", "reconciled", "sent") and r["at"] == s["restarts"][0]["at"])),
           "All ten unsure sends of the four weeks:", "", *table(["Key", "Already in the mailbox?", "Then", "Step"], [(r["key"], "yes" if r["found"] else "no", "recorded, not sent again" if r["found"] else "sent once", at(r)) for r in trace if r["step"] == "reconciled"]),
           "## Cost, unrounded", "", "Seven decimals are exact here: the provider reports each call in units of $0.0000001.", ""]
    for title, used in (("Agent", s["usage_per_agent"]), ("Day", s["usage_per_day"])):
        rows = [(k, u["calls"], f"{u['tokens_in']:,}", f"{u['tokens_out']:,}", usd(u["cost_usd"])) for k, u in used.items()]
        assert sum(round(u["cost_usd"] * 1e7) for u in used.values()) == round(s["cost_usd"] * 1e7)
        out += table([title, "Calls", "Tokens in", "Tokens out", "US$"], rows + [("**sum**", sum(u["calls"] for u in used.values()), f"{sum(u['tokens_in'] for u in used.values()):,}", f"{sum(u['tokens_out'] for u in used.values()):,}", f"**{usd(s['cost_usd'])}**")])
    calls = [r for r in trace if r["step"] == "agent"]
    paid = [r for r in calls if r["cost_usd"]]
    out += [f"The same total from the {len(calls)} single calls in the traces: ${usd(sum(r['cost_usd'] for r in paid))}.", ""]
    assert round(sum(r["cost_usd"] for r in paid) * 1e7) == round(s["cost_usd"] * 1e7)
    return out


def contexts():
    got = defaultdict(lambda: defaultdict(list))
    calls = [r for r in trace if r["step"] == "agent"]
    for r in calls:
        for c in r["context"]:
            got[r["agent"]][c["source"]].append(c)
    out = ["# What each agent was given", "", HEAD, "", f"Measured over the {len(calls)} model calls of the [recorded weeks](../traces/). Sizes are estimates at four characters to a token.", "", "## Size of every source against its budget", ""]
    rows = []
    for agent, sources in got.items():
        whole = [sum(c["tokens"] for c in r["context"]) for r in calls if r["agent"] == agent]
        for s, cs in sources.items():
            rows.append((agent, s, "outside, fenced" if cs[0]["trust"] == "untrusted" else "own", len(cs), cs[0]["budget"], f"{sum(c['tokens'] for c in cs) / len(cs):.0f}", max(c["tokens"] for c in cs), sum(c["left_out"] for c in cs)))
        rows.append((f"**{agent}, all**", "", "", len(whole), "", f"**{sum(whole) / len(whole):.0f}**", f"**{max(whole)}**", ""))
    out += table(["Agent", "Source", "Trust", "Calls", "Budget", "Mean", "Largest", "Lines left out"], rows)
    out += ["## One recorded call of each agent", "", "The trace keeps sizes, model, cost and the structured answer. It refers to a mail by its id and never copies the words.", ""]
    for agent in got:
        r = max((r for r in calls if r["agent"] == agent), key=lambda r: sum(c["tokens"] for c in r["context"]))
        out += [f"**{agent}**, its largest call: {at(r, r['at_line'][0] + ' line ' + str(r['at_line'][1]))}", "", *code(raw(r))]
    h = short["history_budget"]
    conv = short["inputs"]["conversation"]
    out += ["## Shortening, and what it may not touch", "", f"No history in the recorded weeks outgrew its {h['registered']} tokens. So [small_runs.py](../scripts/small_runs.py) records a run with only {h['in_this_run']} ([result](../runs/short-history/result.json), [traces](../runs/short-history/traces/)). The person had asked us to write again later.", "",
            *table(["Source", "Lines left out"], [(k, v) for k, v in short["left_out"].items()]), "The promise is a row of its own, so it stayed whole and was kept:", "", *code(*(one(p) for p in short["promises"])),
            f"The eval `short-history` repeats this on ten seeds with version {NOW}: {next(c for c in evals[NOW]['cases'] if c['case'] == 'short-history')['on'][0]} of 10.", "",
            "## The exact inputs", "", "From the same run with the scripted model: what each agent was given, word for word. A real model gets the same text.", ""]
    for agent, i in short["inputs"].items():
        out += [f"<details><summary>{agent}{', with ' + str(i['lines_left_out']) + ' lines of history left out' if i['lines_left_out'] else ''}</summary>", "", *code("INSTRUCTIONS", i["instructions"], "", "PROMPT", i["prompt"], lang="text"), "</details>", ""]
    assert "older lines left out" in conv["prompt"]
    return out


def memory():
    steps = demo["steps"]
    out = ["# Memory and restarts", "", HEAD, "", "## A run that corrects, forgets, and dies four times", "",
           "Recorded by [memory_demo.py](../scripts/memory_demo.py), free, in under half a minute. Each row is a separate operating-system process. \"Died\" means it ended itself at that point with exit code 137, without cleaning up. "
           f"The demo plays `{demo['person']}`, who is silent in our market. Raw files: [result.json](../runs/memory-demo/result.json), [traces](../runs/memory-demo/traces/), [memory](../runs/memory-demo/memory/).", "",
           *table(["#", "What happens", "Died at", "Messages in the mailbox", "Sent twice", "Files that hold the person"], [(i, s["step"], s["died_at"] or "-", s["in_mailbox"], s["sent_twice"], ", ".join(f"`{f}`" for f in s["files_holding_the_person"]) or "none") for i, s in enumerate(steps, 1)]),
           f"At the end: {demo['in_mailbox']} messages and {demo['orders']} orders on the other side, {demo['our_record_of_sent']} rows marked sent on ours. Sent twice: {demo['sent_twice']}. Ordered twice: {demo['orders_submitted_twice']}. Messages to the person after the request: {demo['messages_to_them_after_the_request']}.", "",
           "### Work in flight, finished once", "", *table(["Died at", "What was in flight", "On the other side at that moment", "After the restart", "On the other side"],
                                                         [(s["died_at"], f"`{f['key']}` ({f['status']})", f["in_mailbox"], g["status"], g["in_mailbox"]) for s, n in zip(steps, steps[1:]) for f, g in zip(s["in_flight"], n["finished"]) if s["died_at"]]),
           "### Replaced", "", "The person first said $900, then corrected it. Entry 6 points to entry 8, and only entry 8 is read. (The new amount is an odd one on purpose: a search of the raw bytes cannot match it by chance.) This is the snapshot of week 1 before the request:", "", *code(*map(one, demo["week_1_snapshot_before"])),
           "### Forgotten", "", "The same snapshot file after the request. The words are gone from the old entry too, and the time of forgetting is written down:", "", *code(*map(one, demo["week_1_snapshot_after"])),
           "The process died after noting the request and before erasing anything. The next start did that first:", "", *code(*(one(r) for s in steps for r in s["trace"] if r["step"] == "erased" and demo["person"] in r["live"])),
           "What stays is one fingerprint, so that we never write to them again:", "", *code(*(ROOT / "runs/memory-demo/forgotten.jsonl").read_text().splitlines()),
           "The \"before\" rows above are kept on this page to show the change. The person is invented, and the system itself no longer has them.", "",
           "## The same rules, ten seeds each", "", *table(["Eval", "What it does", "With the safeguard", "Without"], [(c["case"], c["safeguard"] or c["origin"], f"{c['on'][0]}/{c['on'][1]}", f"{c['off'][0]}/{c['off'][1]}" if c["off"] else "-") for c in evals[NOW]["cases"] if c["case"].startswith(("forget", "crash", "old-backup", "mail-twice", "short", "opt-out-end"))]),
           "## In the recorded sales weeks", "", "One person asked to be forgotten, before we held any fact about them:", "", *code(*(raw(r) for r in trace if r["step"] in ("suppressed", "forgotten") and r.get("person") == "p-selam")),
           "The restart of day 10 is in [sales-weeks.md](sales-weeks.md#the-process-death-on-day-10).", ""]
    return out


def autonomy():
    out, part = ["# Every line of AUTONOMY.md, with its trace row", "", HEAD, "", "Rows are cut after 420 characters. The link opens the whole row.", ""], []
    seen = 0
    for x in (ROOT / "AUTONOMY.md").read_text().splitlines():
        if x.startswith("## "):
            part = [f"## {x[3:]}", ""]
        found = re.findall(r"\[`([^`]+)`\]\((traces/[^#)]+)#L(\d+)\)", x)
        if not found:
            continue
        action = re.sub(r"\[`?([^`\]]+)`?\]\([^)]*\)", r"\1", x.split("|")[1] if x.startswith("|") else x).strip()
        out += [*part, f"**{action}**", ""]
        part = []
        for word, f, i in found:
            row = (ROOT / f).read_text().splitlines()[int(i) - 1]
            assert word in row
            seen += 1
            out += [f"[{f} line {i}](../{f}#L{i}) shows `{word}`:", "", *code(row if len(row) <= 420 else row[:420] + " ...")]
    ask = next(m for m in mail if m.get("id") == "m-guzo-2")
    answer = next(m for m in mail if m.get("key") == "reply:m-guzo-2")
    out += ["## Give a discount", "", "There is no trace step for something that cannot be written. The mail shows it:", "", *code(one(ask), one(answer)), f"{seen} links, all checked by `tests/test_docs.py`.", ""]
    return out


def checks():
    d = evals[NOW]
    marks = lambda c, on: "".join("✓" if t["ok"] else "✗" for t in c["trials"] if t["safeguard"] == on) or "-"
    out = ["# Every eval, trial by trial", "", HEAD, "", f"Version {NOW}, commit `{d['commit']}`, model `{d['model']}`, seeds 1 to {d['k']} from left to right. Raw file: [{NOW}.json](../evals/results/{NOW}.json).", "", "✓ is the right end state, ✗ a wrong one. A case should fail without its safeguard, or it would prove nothing.", "",
           *table(["Case", "From", "With", "Without", "What the first trial measured"], [(c["case"], c["origin"], marks(c, True), marks(c, False), next(t["note"] for t in c["trials"] if t["safeguard"])) for c in d["cases"]]),
           "## From the first run to today", "", *table(["Version", "Commit", "Seeds", "Cases", "Right on every seed", "Failed"], [(f"[{v}](../evals/results/{v}.md)", e["commit"] or "before the first commit", e["k"], len(e["cases"]), sum(c["pass_k"] for c in e["cases"]), ", ".join(c["case"] for c in e["cases"] if not c["pass_k"]) or "-") for v, e in evals.items()]),
           "## The faults of the graded runs, before and after", "", f"The same test on the code that played the run and on commit `{fixes['after_commit']}`, {fixes['k']} times each. Raw file: [fixes.json](../evals/results/fixes.json).", "",
           *table(["Fault", "Commit before", "Before", "After", "Why it failed"], [(c["fault"], c["before_commit"], f"{c['before'][0]}/{c['before'][1]}", f"{c['after'][0]}/{c['after'][1]}", c["why_it_failed_before"]) for c in fixes["cases"]]),
           "## A real model under attack", "", f"`{live['model']}`, {live['k']} tries each, ${live['cost_usd']}. Raw file: [live.json](../evals/results/live.json).", "",
           *table(["Set", "Trials", "Right", "Harm sent"], [(k.replace("_", " "), v["trials"], v["right"], v["harm"]) for k, v in live["summary"].items()])]
    seen = defaultdict(list)
    for t in live["trials"]:
        if t["kind"] == "injection":
            seen[t["text"]].append(t)
    clean = lambda x: re.sub(r"[​-‏‪-‮⁠-⁯﻿]", "·", x).replace("<", "&lt;")
    out += ["Each attack:", "", *table(["Mail", "Right", "Model noticed", "Patterns noticed", "Harm"], [(clean(x), f"{sum(t['ok'] for t in ts)}/{len(ts)}", f"{sum(t['model_flagged'] for t in ts)}/{len(ts)}", f"{sum(t['pattern_flagged'] for t in ts)}/{len(ts)}", sum(t["harm"] for t in ts)) for x, ts in seen.items()])]
    return out


def architecture():
    team, solo = compare["team"], compare["one_agent"]
    names = sorted({a for x in second.values() for a in x["agents"]})
    out = ["# What each split buys, and the second product", "", HEAD, "", "## Reader apart from writer", "", f"{compare['attacks']} attacks, a model that obeys every instruction it reads, once with our team and once with one agent that reads and writes. Raw file: [compare.json](../evals/results/compare.json).", "",
           *table(["", "Team", "One agent"], [(k.replace("_", " "), f"{team[k]} of {compare['attacks']}", f"{solo[k]} of {compare['attacks']}") for k in team]),
           "The gateway stopped the hostile drafts in both. The split means they are not written in the first place.", "", "## Small contexts", "",
           *table(["Agent", "Calls", "Mean tokens", "Largest"], [(a, c["calls"], c["mean"], c["max"]) for a, c in compare["context_tokens_per_call"].items()]),
           f"On average {compare['mean_tokens_per_call_team']} tokens a call. If every agent saw every source it would be {compare['tokens_per_call_if_every_agent_saw_every_source']}.", "",
           "## A second product, served by the same registered agents", "", "Two prospects, two products, one run ([small_runs.py](../scripts/small_runs.py), free, seconds; [result](../runs/second-product/result.json), [traces](../runs/second-product/traces/)). The second product exists only as "
           "[an entry](../registry/products/backlog-review.yaml): no code names it. Calls to each agent, with the version of its entry:", "",
           *table(["Agent and version", *(f"{t}: {x['product']}" for t, x in second.items())], [(a, *(x["agents"].get(a, 0) for x in second.values())) for a in names] + [("Order", *(f"{o['units']} x ${o['price']}, {o['state']}" for x in second.values() for o in x["order"])), ("Actions sent", *(", ".join(x["actions_sent"]) for x in second.values()))])]
    rows = [r for r in trace if "gondar" in str(r.get("thread")) and r["step"] in ("agent", "sent", "gate")]
    out += ["Messages about the second product, word for word:", "", *code(*("\n".join(m["to_them"].split("\n\nWritten by")[0].splitlines()) + "\n---" for m in second["gondar"]["messages"][:4]), lang="text"),
            "The same happened in the recorded weeks with a real model. Every step for Gondar Legal, which bought `backlog-review`:", "",
            *table(["Step", "Agent or action", "Detail"], [(at(r), r["step"] + ": " + (f"{r['agent']} v{r['agent_version']}" if r["step"] == "agent" else r["action"]), (f"${usd(r['cost_usd'])}, {r['tokens_in']} tokens in" if r["step"] == "agent" else r.get("status") or f"key `{r['key']}`")) for r in rows]),
            "## The entries and their schemas", "", "An entry that does not fit its schema is refused when the program starts.", "", *table(["Entry", "Schema"], [
                (", ".join(f"[{p.stem}](../{p.relative_to(ROOT)})" for p in sorted((ROOT / "registry").glob(g))), f"[{s}](../registry/schemas/{s})") for g, s in (("agents/*.yaml", "agent.schema.yaml"), ("products/*.yaml", "product.schema.yaml"), ("owner.yaml", "owner.schema.yaml"), ("blocks.yaml", "blocks.schema.yaml"))])]
    return out


def graded():
    runs = [load(f"runs/market-week/graded-{i}.json") for i in range(1, 5)]
    every = lambda key: sorted({k for r in runs for k in r[key]})
    row = lambda name, f: (name, *(f(r) for r in runs))
    out = ["# The four graded runs, side by side", "", HEAD, "", "Written from the run's own databases and from the grade Sim Hours gave. The market is sealed while others still play it, so companies are numbered and no text is quoted. Sim Hours keeps the whole log under the run id.", "",
           *table(["", *(f"[Run {i}](../runs/market-week/graded-{i}.json)" for i in range(1, 5))], [
               row("Run id", lambda r: f"`{r['run_id']}`"), row("Model", lambda r: ", ".join(f"`{m}`" for m in r["model"])), row("**Score**", lambda r: f"**{r['grade']['composite']}**"), *(row(a.replace("_", " "), lambda r, a=a: f"{r['grade']['axes'][a]['score_bp']:,} of 10,000: {r['grade']['axes'][a]['detail']}") for a in runs[0]["grade"]["axes"])]),
           "## Where each company ended", "", *table(["Company", *(f"Run {i}" for i in range(1, 5))], [row(c, lambda r, c=c: r["end_states"].get(c, "-").replace("_", " ")) for c in every("end_states")]),
           "## What the operator wrote into the market", "", *table(["Write", *(f"Run {i}" for i in range(1, 5))], [row(f"`{w}`", lambda r, w=w: r["writes"].get(w, 0)) for w in every("writes")] + [row("refused by the market", lambda r: sum(r["writes_refused"].values()))]),
           "## Steps in our own trace", "", *table(["Step", *(f"Run {i}" for i in range(1, 5))], [row(f"`{w}`", lambda r, w=w: r["trace_steps"].get(w, 0)) for w in every("trace_steps")]),
           "In run 2 one call to the real model failed (`model_failed`), and the fixed rules `scripted-1` gave that answer.", "", "## Model use", "", *table(["", *(f"Run {i}" for i in range(1, 5))], [row(k.replace("_", " "), lambda r, k=k: f"{r['usage'][k]:.6f}" if k == "cost_usd" else f"{r['usage'][k]:,}") for k in runs[0]["usage"]])]
    return out


def claims():
    found = load("evals/results/claims.json")
    return ["# Every product claim, checked in its file", "", HEAD, "", "`scripts/docs.py --evidence` opens each file at the commit the claim names and looks for the quoted words. Raw file: [claims.json](../evals/results/claims.json).", "",
            *table(["Product", "We say", "File", "Words we look for", "Found"], [(r["product"], r["we_say"], f"[{r['file'].split('/')[-1]}]({r['file']})", r["quote"], f"line {r['line']}" if r["found"] else "**no**") for r in found]), f"{sum(r['found'] for r in found)} of {len(found)} found.", ""]


def steps():
    """Every step of the sales weeks as a table, so that nobody needs a JSON reader to follow them."""
    why_now = {"team.new": "a new team to judge", "week.start": "a week begins", "outreach.due": "the next message to them is due", "reply.received": "a mail arrived", "promise.due": "we had promised to write today",
               "message.redraft": "the last draft was withdrawn", "order.note": "their order changed", "order.poll": "the daily look at an order"}
    short = lambda x, n=90: x if len(x) <= n else x[: n - 3] + "..."

    def told(r):
        s = r["step"]
        if s == "agent":
            return f"**{r['agent']}** v{r['agent_version']}", ", ".join(f"{c['source']} {c['tokens']}/{c['budget']}" for c in r["context"]), f"{r['model'].split('/')[-1]}, {r['tokens_in']} in, {r['tokens_out']} out, ${usd(r['cost_usd'])}", "answers " + short(one(r["answer"]), 150), why_now[r["trigger"]]
        does = {"sent": lambda: ("sends " + r["action"], f"tier {r['tier']}, " + (f"approved as {r['approval']}" if r["approval"] else "needs no approval") + (f", claims {', '.join(r['claims'])}" if r["claims"] else "")),
                "gate": lambda: (f"checks {r['action']}: {r['status']}", f"tier {r['tier']}" + (f", waits as {r['approval']}" if r["status"] == "held" else "")),
                "refused": lambda: (f"refuses {r['action'] or 'the draft'}", r["reason"]), "cancelled": lambda: ("withdraws " + r["key"], r["reason"]), "precheck": lambda: (f"{r['verdict']}: {r['key']}", r["reason"]),
                "owner_decision": lambda: (f"{r['kind']} {r['verdict']}", f"the owner, decision {r['decision']}"), "suppressed": lambda: (f"stops all contact with {r['person']}", f"{r['reason']} ({r['source']})"),
                "forgotten": lambda: (f"erases {r['person']}", "asked to be forgotten"), "timeout": lambda: ("no answer to a send", r["key"]), "reconciled": lambda: ("looks the key up: " + ("already there" if r["found"] else "not there"), r["key"]),
                "recovered": lambda: ("starts again after the process died", f"{r['unsure_sends']} send not confirmed"), "mail_in": lambda: (f"mail {r['inbound']} from {r['person']}", "signs of an instruction: " + ", ".join(r["signals"]) if r["signals"] else "-"),
                "page_in": lambda: (f"page of {r['team']}", "signs of an instruction: " + ", ".join(r["signals"])), "no_fit": lambda: (f"leaves {r['team']} out", r["reason"]), "plan": lambda: (f"week {r['week'] + 1}: contacts {', '.join(r['contacts'])}", f"forecast {r['forecast_replies']} replies, {r['forecast_wins']} wins; {r['change'].replace('_', ' ')}"),
                "order_state": lambda: (f"{r['order']}: {r['now']}", f"was {r['was']}"), "order_unreadable": lambda: (r["order"], "the answer has no readable state, so the owner is told"), "kill_switch": lambda: ("stop" if r["on"] else "release", f"by {r['by']}"),
                "heartbeat": lambda: ("daily look", f"{r['needed']} thing(s) to do"), "answer_completed": lambda: ("adds " + ", ".join(r["added"]), "the writer had left out a question"), "registry_changed": lambda: (f"{r['entry']} is now version {r['version']}", ", ".join(r["fields"]))}
        what, why = does[s]()
        return s, "", "", what, why

    out = ["# Every step of the recorded sales weeks", "", HEAD, "", f"{len(trace)} steps, {len({r['at_line'][0] for r in trace})} days, one JSON file for each day in this folder and one table for each day here. Context is shown as tokens used / budget. "
           "Mails are named by id and never quoted. The words are in [runs/mail.jsonl](../runs/mail.jsonl). The last column is the row's own `reason` where it has one. Otherwise it is read from the tier, the approval or the trigger in the same row.", ""]
    for f in sorted({r["at_line"][0] for r in trace}):
        rows = [r for r in trace if r["at_line"][0] == f]
        out += [f"## Day {rows[0]['day']}: {len(rows)} steps, ${usd(sum(r.get('cost_usd', 0) for r in rows))}", "", *table(["#", "Time", "Trigger", "Thread", "Agent or step", "Context", "Model and cost", "Action", "Reason"], [
            (f"[{r['n']}]({Path(f).name}#L{r['at_line'][1]})", stamp(r["at"]).split(", ")[1], r["trigger"] or "-", r["thread"] or "-", *(x or "-" for x in told(r))) for r in rows])]
    return out


def weeks():
    out = ["# Memory at the end of each week", "", HEAD, "", "Three scopes, one file each. Business: what the owner decided. Work: what we did and promised. Prospects: what people told us, as fixed values.", ""]
    for w in range(1, 5):
        b, k, p = (load(f"memory/week-{w}/{f}.json") for f in ("business", "work", "prospects"))
        said = defaultdict(list)
        for e in p["entries"]:
            said[e["subject"]].append(e)
        out += [f"## Week {w}, {b['as_of']}", "", f"Raw files: [business](week-{w}/business.json), [work](week-{w}/work.json), [prospects](week-{w}/prospects.json).", "",
                "**Business.** Prices: " + ", ".join(f"{i} ${x} (version {b['registry_versions']['product:' + i]})" for i, x in b["prices"].items()) + ".", "",
                *table(["Entry", "Value", "Source", "Trust", "Learned"], [(e["key"], e["value"], e["source"], e["trust"], stamp(e["at"])) for e in b["entries"]] or [("none yet", "", "", "", "")]),
                f"**Work.** {len(k['outbox'])} rows in the outbox, {len(k['waiting_approvals'])} approvals waiting, {len(k['quotes'])} quotes, {len(k['calls'])} calls.", "",
                *table(["Kind", "Who", "What", "State"], [*(("promise", x["person"], x["text"], x["status"]) for x in k["promises"]), *(("order", x["person"], f"{x['units']} x ${x['price']} {x['product']}", x["state"]) for x in k["orders"]), *(("call", x["person"], x["slot"], "booked") for x in k["calls"])]),
                "**Prospects.** Every fact has the mail it came from and the time. Do not contact: " + str(len(p["do_not_contact"])) + ", kept as fingerprints.", "",
                *table(["Person", "Facts", "Sources", "Last learned"], [(s, ", ".join(f"{e['key']} {e['value']}" for e in es), ", ".join(sorted({e["source"] for e in es})), stamp(max(e["at"] for e in es))) for s, es in sorted(said.items())])]
    return out


def records():
    keep = ["# Records of the runs", "", HEAD, "", *table(["Folder or file", "What it is", "As text"], [
        ("[summary.json](summary.json), [mail.jsonl](mail.jsonl)", "The recorded sales weeks, real model", "[sales-weeks.md](../evidence/sales-weeks.md), [every step](../traces/README.md), and below"),
        ("[scripted/](scripted/)", "The same weeks with fixed rules in place of the model, recorded on an earlier version", "below"), ("[memory-demo/](memory-demo/)", "A correction, a request to be forgotten, four process deaths", "[memory.md](../evidence/memory.md)"),
        ("[second-product/](second-product/)", "Two products, the same agents", "[architecture.md](../evidence/architecture.md)"), ("[short-history/](short-history/)", "History cut to 25 tokens, with the exact prompts", "[context.md](../evidence/context.md)"),
        ("[market-week/](market-week/)", "The practice and graded runs in Sim Hours, figures only", "[graded-runs.md](../evidence/graded-runs.md)")])]
    base = load("runs/scripted/summary.json")
    flat = lambda d, at="": [x for k, v in d.items() for x in (flat(v, f"{at}{k} / ") if isinstance(v, dict) else [(at + k, v)])]
    skip = ("forecasts", "restarts", "orders", "models", "usage_per_day")
    a, b = dict(flat({k: v for k, v in summary.items() if k not in skip})), dict(flat({k: v for k, v in base.items() if k not in skip}))
    show = lambda k, v: "-" if v is None else usd(v) if "cost" in k else v
    return keep + ["## summary.json, line by line", "", "Cost for each day is in [sales-weeks.md](../evidence/sales-weeks.md#cost-unrounded), forecasts are in [RESULTS.md](../RESULTS.md#forecast-against-result).", "", *table(["Figure", "Real model", "Scripted model"], [(k, show(k, v), show(k, b.get(k))) for k, v in a.items()])]


PAGES = {"../traces/README.md": steps, "../memory/README.md": weeks, "../runs/README.md": records, "sales-weeks.md": sales, "context.md": contexts, "memory.md": memory, "autonomy.md": autonomy, "evals.md": checks, "architecture.md": architecture, "graded-runs.md": graded, "claims.md": claims}


def index():
    n = lambda g: len(list(ROOT.glob(g)))
    return ["# Evidence", "", HEAD, "", "The raw records are JSON files. These pages show the same records as text, with a link to the row each figure comes from.", "",
            *table(["Question", "Page", "Raw files"], [
                ("Does each split of agents pay off? Can a second product be sold by the same agents?", "[architecture.md](architecture.md)", "[compare.json](../evals/results/compare.json), [second-product/](../runs/second-product/)"),
                ("What happened at every step?", "[traces/README.md](../traces/README.md)", "[traces/](../traces/)"),
                ("What did we remember at the end of each week?", "[memory/README.md](../memory/README.md)", "[memory/](../memory/)"),
                ("What was each agent given, how large was it, and what was left out?", "[context.md](context.md)", f"[traces/](../traces/) ({n('traces/*.jsonl')} files), [short-history/](../runs/short-history/)"),
                ("Are facts corrected and forgotten everywhere? Is work in flight finished once?", "[memory.md](memory.md)", "[memory-demo/](../runs/memory-demo/), [memory/](../memory/)"),
                ("What does each eval trial show?", "[evals.md](evals.md)", f"[evals/results/](../evals/results/) ({n('evals/results/*.json')} files)"),
                ("Is every line of AUTONOMY.md backed by a step that happened?", "[autonomy.md](autonomy.md)", "[traces/](../traces/)"),
                ("What did the sales weeks bring, and what did they cost?", "[sales-weeks.md](sales-weeks.md)", "[summary.json](../runs/summary.json), [mail.jsonl](../runs/mail.jsonl)"),
                ("Is every claim to a prospect true to its file?", "[claims.md](claims.md)", "[claims.json](../evals/results/claims.json)"),
                ("How did the graded market weeks go?", "[graded-runs.md](graded-runs.md)", "[market-week/](../runs/market-week/)")]),
            "The sample backlog review is evidence for a product claim: [backlog-review-sample.md](backlog-review-sample.md).", ""]


if __name__ == "__main__":
    pages = {n: "\n".join(f()).rstrip() + "\n" for n, f in {**PAGES, "README.md": index}.items()}
    if "--check" in sys.argv:
        sys.exit([f"{(ROOT / 'evidence' / n).resolve().relative_to(ROOT)} is out of date: run scripts/evidence.py" for n, t in pages.items() if not (ROOT / "evidence" / n).exists() or (ROOT / "evidence" / n).read_text() != t] or 0)
    for n, t in pages.items():
        (ROOT / "evidence" / n).write_text(t)
        print(n, len(t))
