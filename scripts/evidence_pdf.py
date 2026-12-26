"""Prints the evidence pages, the schemas and every trace step into one PDF, for readers who cannot open JSON files.

uv run --with markdown python scripts/evidence_pdf.py <out.pdf>        needs Google Chrome or Chromium
Links in the PDF open the commit it was made from, so commit and push first.
"""
import html
import json
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import markdown

ROOT = Path(__file__).parents[1]
git = lambda *a: subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
if git("status", "--porcelain"):
    sys.exit("commit first: the PDF names the commit it shows")
commit, repo = git("rev-parse", "HEAD"), "https://github.com/Lilly-jhr/operator-agent"
summary = json.loads((ROOT / "runs/summary.json").read_text())
PAGES = ["evidence/sales-weeks.md", "evidence/architecture.md", "evidence/context.md", "evidence/memory.md", "memory/README.md", "evidence/evals.md", "evidence/autonomy.md", "evidence/graded-runs.md", "evidence/claims.md", "runs/README.md", "traces/README.md"]
ROWS = [("Architecture", "Reader apart from writer, measured. A second product through the same agents, repeatable.", ["evidence/architecture.md"], "The four registry schemas are printed at the end."),
        ("Context", "Every source against its budget, one real trace row for each agent, the exact prompts, what was left out.", ["evidence/context.md"], ""),
        ("Memory and persistence", "A fact replaced, a person forgotten in every copy, work in flight finished once after four process deaths.", ["evidence/memory.md", "memory/README.md"], ""),
        ("Validation and tests", "Every eval trial, each fix before and after, and the goal's measure next to the sales weeks.", ["evidence/evals.md", "evidence/sales-weeks.md", "evidence/graded-runs.md"], ""),
        ("Control and truth", "Each line of AUTONOMY.md with its trace row, and every step of the four weeks.", ["evidence/autonomy.md", "traces/README.md"], ""),
        ("Cost and claims", f"Costs with all decimals: each table adds up to ${summary['cost_usd']:.7f}. Every product claim checked in its file.", ["evidence/sales-weeks.md", "evidence/claims.md", "runs/README.md"], "")]
name = lambda p: p.replace("/", "-").replace(".", "-")


def page(path):
    text = (ROOT / path).read_text()
    text = re.sub(r"</?details>|</?summary>", lambda m: "**" if "summary" in m[0] else "", text)       # nothing may stay folded on paper
    here = posixpath.dirname(path)

    def aim(m):
        target, _, mark = m[2].partition("#")
        full = posixpath.normpath(posixpath.join(here, target)) if target else path
        return f"{m[1]}(#{name(full)})" if full in PAGES else f"{m[1]}({repo}/blob/{commit}/{full}{'#' + mark if mark else ''})"
    text = re.sub(r"(\])\((?!https?:)([^)]+)\)", aim, text)
    body = markdown.markdown(text, extensions=["tables", "fenced_code"])
    return f'<section id="{name(path)}" class="{"wide" if path.startswith("traces") else ""}"><p class="path">{path}</p>{body}</section>'


records = git("log", "-1", "--format=%h", "--", "traces/day-00.jsonl")
rows = "".join(f"<tr><td><b>{r}</b></td><td>{html.escape(what)} {html.escape(more)}</td><td>{'<br>'.join(f'<a href=#{name(p)}>{p}</a>' for p in where)}</td></tr>" for r, what, where, more in ROWS)
cover = f"""<section class="cover"><h1>Operator agent: the evidence as text</h1>
<p>Repository: <a href="{repo}">{repo}</a><br>Commit: <code>{commit}</code></p>
<p>The records behind our figures are JSON files in the repository. This document prints the same records as text, for a reader whose view leaves those files out. Every page is written by <code>scripts/evidence.py</code> from the recorded files
and is also in the repository under the path above its title. Nothing in it is typed by hand except this page. The paid sales weeks were recorded once, in commit <code>{records}</code>.</p>
<table><tr><th>Rubric row</th><th>What is shown</th><th>Pages</th></tr>{rows}</table>
<p>Known gaps, and what these records do not show, are in <a href="{repo}/blob/{commit}/CLAIMS.md">CLAIMS.md</a>.</p></section>"""
schemas = '<section><h1>The registry: schemas and product entries</h1>' + "".join(f"<h3>{p}</h3><pre>{html.escape((ROOT / p).read_text())}</pre>" for p in [*sorted(str(f.relative_to(ROOT)) for f in ROOT.glob("registry/schemas/*.yaml")), "registry/products/backlog-review.yaml", "registry/products/delivery-harness.yaml"]) + "</section>"
css = """@page{size:A4;margin:14mm 12mm} @page wide{size:A4 landscape;margin:10mm} body{font:9.5pt/1.4 "DejaVu Sans","Noto Sans",sans-serif;color:#1a1a1a} section{break-before:page} .cover{break-before:auto} .wide{page:wide}
h1{font-size:18pt;margin:0 0 8pt} h2{font-size:12.5pt;margin:14pt 0 5pt;break-after:avoid} h3{font-size:10.5pt;break-after:avoid} .path{color:#777;font-size:8pt;margin:0} a{color:#1a56a8;text-decoration:none}
table{border-collapse:collapse;width:100%;font-size:8pt;margin:4pt 0 9pt} th,td{border:.5pt solid #ccc;padding:2.5pt 4pt;text-align:left;vertical-align:top;overflow-wrap:anywhere} th{background:#f1f1f1;overflow-wrap:normal} .cover td:last-child{white-space:nowrap} tr{break-inside:avoid}
pre{background:#f6f6f6;padding:6pt;font:7pt/1.35 "DejaVu Sans Mono",monospace;white-space:pre-wrap;overflow-wrap:anywhere} code{font:.92em "DejaVu Sans Mono",monospace;overflow-wrap:anywhere} .wide table{font-size:6pt} .wide td{padding:1.2pt 2.5pt} .wide td:nth-child(-n+2){white-space:nowrap}"""
with tempfile.TemporaryDirectory() as d:
    f = Path(d) / "evidence.html"
    f.write_text(f'<!doctype html><meta charset="utf-8"><title>Operator agent: the evidence as text</title><style>{css}</style>{cover}{"".join(map(page, PAGES[:-1]))}{schemas}{page(PAGES[-1])}')
    chrome = next(c for c in ("google-chrome", "chromium", "chromium-browser") if shutil.which(c))
    subprocess.run([chrome, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", f"--user-data-dir={d}/profile", f"--print-to-pdf={Path(sys.argv[1]).resolve()}", f.as_uri()], check=True, capture_output=True, timeout=110)
print(sys.argv[1], Path(sys.argv[1]).stat().st_size)
