"""Real processes: killed at the worst moments, stopped from outside, and started twice."""
import os
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
ENV = {**os.environ, "PYTHONPATH": f"{ROOT / 'src'}{os.pathsep}{ROOT}"}


def start(folder, *more, **env):
    return subprocess.Popen([sys.executable, "-m", "operator_agent", "run", "--folder", str(folder), *more], cwd=ROOT, env={**ENV, **env}, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def count(folder, sql="SELECT count(*) FROM sent"):
    try:
        with sqlite3.connect(folder / "market.db", timeout=5) as c:
            return c.execute(sql).fetchone()[0]
    except sqlite3.OperationalError:
        return 0


TWICE = "SELECT count(*) FROM (SELECT key FROM sent GROUP BY key HAVING count(*)>1)"


@pytest.mark.parametrize("point", ["before_send", "after_send"])
def test_process_death_sends_nothing_twice(tmp_path, point):
    assert start(tmp_path, "--days", "7", "--crash-at", point, OPERATOR_HARD_CRASH="1").wait(60) == 137
    p = start(tmp_path, "--days", "7")
    assert p.wait(60) == 0, p.stderr.read()
    assert count(tmp_path) > 5 and count(tmp_path, TWICE) == 0


def test_sigkill_then_restart(tmp_path):
    p = start(tmp_path, "--days", "14")
    while count(tmp_path) < 8:
        time.sleep(0.02)
    p.kill()
    p.wait()
    assert start(tmp_path, "--days", "14").wait(60) == 0
    assert count(tmp_path, TWICE) == 0


def test_kill_switch_stops_a_running_process(tmp_path):
    p = start(tmp_path)
    while count(tmp_path) < 8:
        time.sleep(0.02)
    subprocess.run([sys.executable, "-m", "operator_agent", "stop", "--folder", str(tmp_path)], cwd=ROOT, env=ENV, check=True)
    time.sleep(0.2)
    n = count(tmp_path)
    assert p.wait(60) == 0
    # The script releases the switch on day 17 of its own run; nothing may leave between now and then.
    late = count(tmp_path, f"SELECT count(*) FROM (SELECT n,at FROM sent WHERE n>{n}) WHERE at<{17 * 1440 + 13 * 60}")
    assert late == 0


def test_two_workers_cannot_share_one_folder(tmp_path):
    p = start(tmp_path)
    while count(tmp_path) < 1:
        time.sleep(0.02)
    q = start(tmp_path)
    assert q.wait(60) != 0 and "BlockingIOError" in q.stderr.read()
    p.kill()
    p.wait()


def test_a_short_run_writes_only_the_weeks_it_reached(tmp_path):
    assert start(tmp_path, "--days", "8").wait(60) == 0
    assert sorted(p.name for p in (tmp_path / "memory").iterdir()) == ["week-1", "week-2"]
    assert sorted(p.name for p in (tmp_path / "backups").iterdir()) == ["week-1.db", "week-2.db"]
