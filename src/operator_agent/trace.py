"""One JSON line per step. Traces refer to outside text by id and never copy it. The facts a reader found are blanked when that person asks (erase.py)."""
import json
from pathlib import Path


class Trace:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        rows = [x for f in sorted(self.folder.glob("*.jsonl")) for x in f.read_text().splitlines()]
        self.n, self.last = len(rows), max((json.loads(x)["at"] for x in rows), default=0)      # numbering goes on after a restart
        self.trigger = self.thread = None
        self.at = 0

    def write(self, step, **f):
        self.n += 1
        row = {"n": self.n, "at": self.at, "day": self.at // 1440, "trigger": self.trigger, "thread": self.thread, "step": step, **f}
        with open(self.folder / f"day-{self.at // 1440:02d}.jsonl", "a") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
