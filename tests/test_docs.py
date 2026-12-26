"""The documents must match the files they point to."""
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]


def test_every_autonomy_link_shows_the_step_it_names():
    links = re.findall(r"\[`([^`]+)`\]\((traces/[^#)]+)#L(\d+)\)", (ROOT / "AUTONOMY.md").read_text())
    assert len(links) > 20
    for word, file, line in links:
        assert word in (ROOT / file).read_text().splitlines()[int(line) - 1], (word, file, line)


def test_nothing_happened_while_stopped():
    rows = [json.loads(x) for f in sorted((ROOT / "traces").glob("*.jsonl")) for x in f.read_text().splitlines()]
    off, on = (r["n"] for r in rows if r["step"] == "kill_switch")
    assert on == off + 1


def test_local_links_exist():
    for doc in [*ROOT.glob("*.md"), *ROOT.glob("evidence/*.md"), *(ROOT / d / "README.md" for d in ("traces", "memory", "runs"))]:
        for target in re.findall(r"\]\((?!https?:)([^)#]+)", doc.read_text()):
            assert (doc.parent / target).exists(), (doc.name, target)


def test_evidence_pages_match_their_files():
    p = subprocess.run([sys.executable, "scripts/evidence.py", "--check"], cwd=ROOT, capture_output=True, text=True)
    assert p.returncode == 0, p.stderr


def test_result_figures_match_the_summary():
    s, text = json.loads((ROOT / "runs/summary.json").read_text()), (ROOT / "RESULTS.md").read_text()
    assert f"Result: {s['goal']['teams_won']}**" in text and f"({s['goal']['calls']} calls, {s['goal']['pilots']} pilots)" in text
    assert f"| Sent | {s['messages']['sent']}, plus {s['goal']['pilots']} pilot orders |" in text
    for agent, u in s["usage_per_agent"].items():
        assert f"| {agent} | {u['calls']} | {u['tokens_in']:,} | {u['tokens_out']:,} | {u['cost_usd']:.7f} |" in text
    for day, u in s["usage_per_day"].items():
        assert f"| {day} | {u['calls']} | {u['tokens_in']:,} | {u['tokens_out']:,} | {u['cost_usd']:.7f} |" in text
    assert f"**${s['cost_usd']:.7f} in total**" in text
    shown = [sum(round(float(x) * 1e7) for x in re.findall(r"^\|(?: \w+ \|)(?: [\d,]+ \|){3} (\d\.\d{7}) \|$", part, re.M)) for part in text.split("| Day |")]
    assert shown == [round(s["cost_usd"] * 1e7)] * 2        # each table, added up as printed, is the total to the last digit


def test_recorded_mail_stays_in_the_sandbox():
    for x in (ROOT / "runs/mail.jsonl").read_text().splitlines():
        m = json.loads(x)
        assert (m.get("to") or m["from"]).endswith(".example")
