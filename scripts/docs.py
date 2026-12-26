"""Writes OFFER.md and RULES.md from the registry, so they cannot disagree with it. --check fails when a file is out of date; --evidence opens every claim's file and keeps the result in evals/results/claims.json."""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import yaml

ROOT = Path(__file__).parents[1]
read = lambda p: yaml.safe_load(Path(p).read_text())
owner = read(ROOT / "registry/owner.yaml")
products = sorted((read(p) for p in (ROOT / "registry/products").glob("*.yaml")), key=lambda p: -p["price_usd"])


def link(p, c):
    return f"{p['evidence_base']['repo']}/blob/{p['evidence_base']['commit']}/{c['path']}"


def offer():
    out = ["# The offer", "", "Written from `registry/products/` by `scripts/docs.py`. Prices are the starting ones; in the recorded weeks the owner raises the harness to $290 on day 14.", ""]
    for p in products:
        out += [f"## {p['id']}", "", f"**What you get.** {p['outcome']}", "", f"**For whom.** {p['for_whom'][0].upper() + p['for_whom'][1:]}.", "", f"**Price.** ${p['price_usd']} per {p['unit']}.", "",
                f"**Pilot.** {p['pilot']['terms']} ${p['price_usd'] * p['pilot']['units']} in total.", "", "| We say | Where to check it |", "|---|---|"]
        out += [f"| {c['text']} | [{c['path']}]({link(p, c)}) |" for c in p["claims"]]
        out += ["", "**What it does not do**", ""] + [f"- {x['text']}" for x in p["limits"]] + [""]
    return "\n".join(out)


def rules():
    o, tiers = owner, {}
    for a, t in o["tiers"].items():
        tiers.setdefault(t, []).append(a.replace("_", " "))
    names = {"act": "Acts alone", "tell": "Acts, then tells the owner", "approve_template": "Waits once for each template", "approve": "Waits for approval of the exact text", "never": "Never"}
    return "\n".join(["# The owner's rules", "", "Written from `registry/owner.yaml` by `scripts/docs.py`. The gateway enforces them in code; agents are also shown the ones in their scope.", "",
                      "| | Rule | Owner | Scope |", "|---|---|---|---|", *[f"| {r['id']} | {r['text']} | {o['name']} | {r['scope']} |" for r in o["rules"]], "",
                      "## What each action needs", "", "| Tier | Actions |", "|---|---|", *[f"| {names[t]} | {', '.join(a)} |" for t, a in sorted(tiers.items(), key=lambda x: list(names).index(x[0]))], "",
                      f"Other limits in the entry: {o['first_contacts_per_week']} first contacts a week, follow-ups after {o['followup_gap_days'][0]} and {o['followup_gap_days'][1]} days, quotes hold for {o['quote_valid_days']} days, "
                      f"${o['daily_cost_cap_usd']:.0f} a day for models.", "", "The code keeps a floor under these tiers. An entry can make an action stricter. One that makes a price, a pilot or an opt-out looser is refused.", ""])


files = {"OFFER.md": offer(), "RULES.md": rules()}
if "--check" in sys.argv:
    sys.exit([f"{n} is out of date: run scripts/docs.py" for n, t in files.items() if (ROOT / n).read_text() != t] or 0)
if "--evidence" in sys.argv:
    def look(pc):
        p, c = pc
        url = link(p, c).replace("github.com", "raw.githubusercontent.com").replace("/blob/", "/")
        own = p["evidence_base"]["repo"].endswith("/operator-agent")
        text = (ROOT / c["path"]).read_text() if own else httpx.get(url, follow_redirects=True, timeout=60).raise_for_status().text
        found = next(((i, x.strip()) for i, x in enumerate(text.splitlines(), 1) if c["quote"] in x), (None, None))
        return {"product": p["id"], "claim": c["id"], "we_say": c["text"], "file": link(p, c), "read_from": "this repository" if own else url, "quote": c["quote"], "found": found[0] is not None, "line": found[0], "the_line": found[1]}
    with ThreadPoolExecutor(6) as ex:
        rows = list(ex.map(look, [(p, c) for p in products for c in p["claims"]]))
    (ROOT / "evals/results/claims.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False) + "\n")
    for r in rows:
        print("ok " if r["found"] else "BAD", r["product"], r["claim"], "|", (r["the_line"] or "quote not found")[:230])
    sys.exit(sum(not r["found"] for r in rows))
for n, t in files.items():
    (ROOT / n).write_text(t)
