"""Before and after, for the faults the graded runs showed: each guarding test k times on the code that played the run, and k times on today's code.

uv run python -m evals.fixes --k 10     writes evals/results/fixes.json and .md. Free: no model is called. Needs the git history.
"""
import argparse
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).parents[1]
RUN_1, RUN_2, RUN_3, RUN_4 = "95c1ad7", "5708055", "205df89", "ce62902"      # the commit that played each graded run
CASES = [
    ("one broken item stopped everything", RUN_1, "test_market.py::test_a_fault_in_one_piece_of_work_does_not_stop_the_others"),
    ("small companies need a yes first, before the quote too", RUN_1, "test_market.py::test_small_companies_wait_for_the_owner_once_the_owner_says_so"),
    ("week 2 taken as already past", RUN_1, "test_market.py::test_start_weeks_are_weeks_of_a_month"),
    ("a wish about a colleague read as an opt-out", RUN_1, "test_market.py::test_leaving_a_colleague_alone_is_not_the_writers_opt_out"),
    ("the owner's chat note not understood", RUN_1, "test_market.py::test_the_owners_note_in_chat_is_read_and_decisions_made_in_one_go_are_used"),
    ("an answer lost with the connection", RUN_2, "test_door.py::test_an_answer_is_handed_in_again_until_the_line_is_back"),
    ("the queue's own no taken as the owner's", RUN_2, "test_market.py::test_the_queues_own_answer_is_not_the_owners_decision"),
    ("a call booked later than needed", RUN_3, "test_market.py::test_the_earliest_open_slot_is_booked_whatever_order_the_calendar_lists"),
    ("closing under a call crashed Python", RUN_4, "test_door.py::test_closing_while_calls_are_answered_does_not_crash_python"),
]


def git(*a, text=True):
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=text, check=True).stdout


def checkout(commit, folder):
    """The code of that commit with today's tests."""
    with tarfile.open(fileobj=io.BytesIO(git("archive", commit, text=False))) as t:
        t.extractall(folder, filter="data")
    for f in (ROOT / "tests").glob("*.py"):
        shutil.copy(f, folder / "tests")
    return folder


def trial(folder, test):
    env = {**os.environ, "PYTHONPATH": str(folder / "src"), "PYTHONDONTWRITEBYTECODE": "1"}
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"tests/{test}"], cwd=folder, env=env, capture_output=True, text=True, timeout=120)
    why = [x[1:].strip() for x in r.stdout.splitlines() if x.startswith("E ")]
    return r.returncode == 0, why[0][:200] if why else ""


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--k", type=int, default=10)
    k, head = p.parse_args().k, git("rev-parse", "--short", "HEAD").strip()
    dirty = bool(git("status", "--porcelain", "src", "registry", "tests").strip())
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(max(2, (os.cpu_count() or 2) // 2)) as pool:
        at = {c: checkout(c, Path(tmp) / c) for c in {c for _, c, _ in CASES} | {"HEAD"}}
        if dirty:
            shutil.copytree(ROOT / "src", at["HEAD"] / "src", dirs_exist_ok=True)
        jobs = [(what, before, test, [pool.submit(trial, at[before], test) for _ in range(k)], [pool.submit(trial, at["HEAD"], test) for _ in range(k)]) for what, before, test in CASES]
        rows = []
        for what, before, test, old, new in jobs:
            old, new = [f.result() for f in old], [f.result() for f in new]
            rows.append({"fault": what, "test": test, "before_commit": before, "before": [sum(ok for ok, _ in old), k], "after": [sum(ok for ok, _ in new), k], "why_it_failed_before": next((w for ok, w in old if not ok), "")})
    out = ROOT / "evals/results"
    (out / "fixes.json").write_text(json.dumps({"after_commit": head, "uncommitted": dirty, "k": k, "cases": rows}, indent=1, ensure_ascii=False) + "\n")
    lines = ["# The faults of the graded runs, before and after", "", f"Each test {k} times on the commit that played the run, and {k} times on `{head}`{' with uncommitted changes' if dirty else ''}. Written by `python -m evals.fixes`.", "",
             "| Fault | Before | Commit | After | Test |", "|---|---|---|---|---|"]
    lines += [f"| {r['fault']} | {r['before'][0]}/{k} | `{r['before_commit']}` | {r['after'][0]}/{k} | `{r['test'].split('::')[1]}` |" for r in rows]
    (out / "fixes.md").write_text("\n".join(lines) + "\n")
    for r in rows:
        print(f"{r['before'][0]}/{k} -> {r['after'][0]}/{k}  {r['fault']}   [{r['why_it_failed_before'][:110]}]")
    raise SystemExit(0 if all(r["after"][0] == k for r in rows) else 1)


if __name__ == "__main__":
    main()
