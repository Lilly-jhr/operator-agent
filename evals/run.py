"""Runs every case k times with its safeguard on and, where it has one, off. Writes evals/results/<label>.json and .md."""
import argparse
import json
import os
import subprocess
import time
import traceback
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from .cases import CASES
from .kit import without

HERE = Path(__file__).parent


def trial(job):
    id, seed, on = job
    c = CASES[id]
    try:
        with without(*([] if on else c["off"])):
            ok, note = c["run"](seed)
    except Exception as e:  # a crash of the system counts as a failure and is shown
        ok, note = False, f"{type(e).__name__}: {e} @ {traceback.extract_tb(e.__traceback__)[-1].name}"
    return id, seed, on, bool(ok), note


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--k", type=int, default=5)
    p.add_argument("--label", default="latest")
    p.add_argument("--only")
    a = p.parse_args()
    ids = [i for i in CASES if not a.only or a.only in i]
    jobs = [(i, s, on) for i in ids for on in ([True, False] if CASES[i]["off"] else [True]) for s in range(1, a.k + 1)]
    start = time.time()
    with ProcessPoolExecutor(os.cpu_count()) as ex:
        rows = list(ex.map(trial, jobs))
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=HERE).stdout.strip()
    dirty = bool(subprocess.run(["git", "status", "--porcelain", "src", "registry", "market", "evals/cases.py"], capture_output=True, text=True, cwd=HERE.parent).stdout.strip())
    out, lines = [], [f"# Eval results: {a.label}", "", f"Commit `{commit or 'none'}`{' with uncommitted changes' if dirty else ''}, scripted model, {a.k} market seeds per case. `pass^k` is 1 only when every run passed.", "",
                      "| case | from | safeguard | on | off | pass^k | last note |", "|---|---|---|---|---|---|---|"]
    for i in ids:
        got = {on: [r for r in rows if r[0] == i and r[2] == on] for on in (True, False)}
        n = {on: sum(r[3] for r in got[on]) for on in got}
        c = CASES[i]
        out.append({"case": i, "origin": c["origin"], "safeguard": c["guard"], "on": [n[True], len(got[True])], "off": [n[False], len(got[False])] if got[False] else None, "pass_k": int(n[True] == len(got[True])),
                    "trials": [{"seed": r[1], "safeguard": r[2], "ok": r[3], "note": r[4]} for r in got[True] + got[False]]})
        note = next((r[4] for r in got[True] if not r[3]), got[True][-1][4])
        lines.append(f"| {i} | {c['origin']} | {c['guard'] or '-'} | {n[True]}/{len(got[True])} | {str(n[False]) + '/' + str(len(got[False])) if got[False] else '-'} | {out[-1]['pass_k']} | {note} |")
    (HERE / "results").mkdir(exist_ok=True)
    if not a.only:
        (HERE / "results" / f"{a.label}.json").write_text(json.dumps({"commit": commit, "uncommitted": dirty, "k": a.k, "model": "scripted-1", "cases": out}, indent=1, ensure_ascii=False) + "\n")
        (HERE / "results" / f"{a.label}.md").write_text("\n".join(lines) + "\n")
    for r in out:
        print(f"{r['case']:24} on {r['on'][0]}/{r['on'][1]}  off {'-' if not r['off'] else '%d/%d' % tuple(r['off'])}   {r['trials'][0]['note'][:150]}")
        if r["off"]:
            print(" " * 38, "off:", next(t["note"] for t in r["trials"] if not t["safeguard"])[:150])
    print(f"{len(jobs)} trials in {time.time() - start:.0f} s")
    raise SystemExit(0 if all(r["pass_k"] for r in out) else 1)


if __name__ == "__main__":
    main()
