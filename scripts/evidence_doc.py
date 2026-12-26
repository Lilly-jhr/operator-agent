"""Puts the evidence pages into one Word file, to attach or to open as a Google Doc, for readers who cannot open JSON files.

uv run --with python-docx python scripts/evidence_doc.py <out.docx>
Links open the commit it was made from, so commit and push first.
"""
import html
import json
import posixpath
import re
import subprocess
import sys
from pathlib import Path

from docx import Document
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor, Twips

ROOT = Path(__file__).parents[1]
git = lambda *a: subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
if git("status", "--porcelain"):
    sys.exit("commit first: the document names the commit it shows")
commit, repo = git("rev-parse", "HEAD"), "https://github.com/Lilly-jhr/operator-agent"
total = json.loads((ROOT / "runs/summary.json").read_text())["cost_usd"]
PAGES = ["evidence/sales-weeks.md", "evidence/architecture.md", "evidence/context.md", "evidence/memory.md", "memory/README.md", "evidence/evals.md", "evidence/autonomy.md", "evidence/graded-runs.md", "evidence/claims.md"]
blob = lambda p: f"{repo}/blob/{commit}/{p}"
WIDE = 9750         # twentieths of a point between the margins
COVER = f"""# Operator agent: the evidence as text

Repository: [{repo}]({repo})

Commit: `{commit}`

The records behind our figures are JSON files in the repository. This document shows the same records as text, for a reader whose view leaves those files out. Every page is written by `scripts/evidence.py` from the recorded files and is also in the repository. Only this first page is typed by hand.

| Rubric row | What is shown here | Pages |
|---|---|---|
| **Architecture** | Reader apart from writer, measured. A second product through the same agents, repeatable. | [What each split buys](/evidence/architecture.md) |
| **Context** | Every source against its budget, one real trace row for each agent, the exact prompts, what was left out. | [What each agent was given](/evidence/context.md) |
| **Memory and persistence** | A fact replaced, a person forgotten in every copy, work in flight finished once after four process deaths. | [Memory and restarts](/evidence/memory.md), [memory at the end of each week](/memory/README.md) |
| **Validation and tests** | Every eval trial, each fix before and after, and the goal's measure next to the sales weeks. | [Every eval](/evidence/evals.md), [the sales weeks](/evidence/sales-weeks.md), [the graded runs](/evidence/graded-runs.md) |
| **Control and truth** | Each line of AUTONOMY.md with its trace row. | [Every line of AUTONOMY.md](/evidence/autonomy.md) |
| **Cost and claims** | Costs with all decimals: each table adds up to ${total:.7f}. Every product claim checked in its file. | [The sales weeks](/evidence/sales-weeks.md), [every claim](/evidence/claims.md) |

Too long to print here, and readable in the repository without a JSON viewer: [every step of the four weeks](/traces/README.md), [every figure of the summary](/runs/README.md) and [the schemas](/registry/schemas/agent.schema.yaml).

Known gaps, and what these records do not show, are in [CLAIMS.md](/CLAIMS.md).
"""

doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Mm(210), Mm(297)
sec.left_margin = sec.right_margin = Twips((11906 - WIDE) // 2)
sec.top_margin = sec.bottom_margin = Mm(19)
for name, size, before, after in (("Normal", 10.5, 0, 6), ("Heading 1", 18, 0, 8), ("Heading 2", 13, 14, 5), ("Heading 3", 11, 10, 4)):
    st = doc.styles[name]
    st.font.name, st.font.size = "Arial", Pt(size)
    st.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), "Arial")
    for a in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        st.element.rPr.rFonts.attrib.pop(qn(a), None)
    st.font.color.rgb = RGBColor(0x1A, 0x1A, 0x1A)
    st.paragraph_format.space_before, st.paragraph_format.space_after, st.paragraph_format.keep_with_next = Pt(before), Pt(after), name != "Normal"
doc.core_properties.title, doc.core_properties.author, doc.core_properties.comments = "Operator agent: the evidence as text", "", ""
for zoom in doc.settings.element.findall(qn("w:zoom")):
    zoom.set(qn("w:percent"), "100")
mark = lambda p: "page_" + re.sub(r"\W", "_", p)


def el(tag, parent=None, **attrs):
    e = OxmlElement(tag)
    for k, v in attrs.items():
        e.set(qn("w:" + k), str(v))
    if parent is not None:
        parent.append(e)
    return e


def say(p, text, here, size=None, bold=False):
    """Bold, code and links; nothing else occurs on these pages."""
    for bit in re.split(r"(\*\*.+?\*\*|`[^`]+`|\[[^\]]+\]\([^)]+\))", text):
        if not bit:
            continue
        if bit.startswith("**"):
            say(p, bit[2:-2], here, size, True)
            continue
        link = re.fullmatch(r"\[([^\]]+)\]\(([^)]+)\)", bit)
        code = bit.startswith("`")
        r = p.add_run(html.unescape(link[1].replace("`", "") if link else bit[1:-1] if code else bit))
        r.bold = bold or None
        if size:
            r.font.size = Pt(size)
        if code:
            r.font.name = "Courier New"
        if link:
            target, _, line = link[2].partition("#")
            full = target if target.startswith("http") else target[1:] if target.startswith("/") else posixpath.normpath(posixpath.join(posixpath.dirname(here), target)) if target else here
            r.font.color.rgb = RGBColor(0x1A, 0x56, 0xA8)
            h = el("w:hyperlink")
            if full in PAGES:
                h.set(qn("w:anchor"), mark(full))
            else:
                h.set(qn("r:id"), p.part.relate_to(full if full.startswith("http") else blob(full) + (f"#{line}" if line else ""), RELATIONSHIP_TYPE.HYPERLINK, is_external=True))
            r._r.addprevious(h)
            h.append(r._r)


def cells(row):
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", row.strip()[1:-1])]


def table(rows, here):
    head, body = cells(rows[0]), [cells(r) for r in rows[2:]]
    plain = lambda c: re.sub(r"\]\([^)]*\)|[*`\[\]]", "", c)
    cols = list(zip(head, *body))
    size = lambda w: len(w) + 0.2 * sum(w.count(m) for m in "✓✗")
    least = [int(min(max(size(w) for c in col for w in re.split(r"\s", plain(c))), 24) * 98 + 290) for col in cols]
    want = [max(int(min(max(size(plain(c)) for c in col), 70) * 92 + 290), m) for col, m in zip(cols, least)]
    full = min(WIDE, sum(want))
    if sum(want) <= WIDE:
        width = want
    elif sum(least) > WIDE:
        width = [x * WIDE // sum(least) for x in least]
    else:
        spare, ask = WIDE - sum(least), [max(w - m, 0) for w, m in zip(want, least)]
        width = [m + (a * spare // sum(ask) if sum(ask) else spare // len(least)) for m, a in zip(least, ask)]
    width[-1] += full - sum(width)
    t = doc.add_table(len(body) + 1, len(head))
    t.style, t.autofit = "Table Grid", False
    pr = t._tbl.tblPr
    for old in pr.findall(qn("w:tblW")):
        pr.remove(old)
    pr.insert(1, el("w:tblW", w=full, type="dxa"))
    borders = el("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el(f"w:{side}", borders, val="single", sz=4, space=0, color="C8C8C8")
    pr.find(qn("w:tblLayout")).addprevious(borders)
    for g, w in zip(t._tbl.tblGrid.findall(qn("w:gridCol")), width):
        g.set(qn("w:w"), str(w))
    for i, (tr, texts) in enumerate(zip(t._tbl.tr_lst, [head, *body])):
        rp = tr.get_or_add_trPr()
        el("w:cantSplit", rp)
        if i == 0:
            el("w:tblHeader", rp)
        for tc, w, text in zip(tr.tc_lst, width, texts):
            tp = tc.get_or_add_tcPr()
            for old in tp.findall(qn("w:tcW")):
                tp.remove(old)
            tp.insert(0, el("w:tcW", w=w, type="dxa"))
            if i == 0:
                el("w:shd", tp, val="clear", color="auto", fill="F0F0F0")
            p = doc._body.add_paragraph()
            tc.replace(tc.p_lst[0], p._p)
            p.paragraph_format.space_after = Pt(1)
            say(p, text, here, 8, bold=i == 0)
    gap = doc.add_paragraph()
    gap.paragraph_format.space_after = Pt(4)
    gap.paragraph_format.line_spacing = Pt(6)


def page(text, here, first=False):
    lines, i = re.sub(r"</?details>\n?|</summary>", "", text).splitlines(), 0
    while i < len(lines):
        x = lines[i]
        i += 1
        if x.startswith("```"):
            j = next(k for k in range(i, len(lines)) if lines[k].startswith("```"))
            p = doc.add_paragraph()
            pp = p._p.get_or_add_pPr()
            el("w:shd", pp, val="clear", color="auto", fill="F5F5F5")
            p.paragraph_format.space_after = Pt(8)
            r = p.add_run("\n".join(lines[i:j]))
            r.font.name, r.font.size = "Courier New", Pt(7.5)
            i = j + 1
        elif x.startswith("|"):
            j = next((k for k in range(i, len(lines)) if not lines[k].startswith("|")), len(lines))
            table(lines[i - 1:j], here)
            i = j
        elif m := re.match(r"(#+) (.*)", x):
            h = doc.add_heading(level=len(m[1]))
            if len(m[1]) == 1:
                h.paragraph_format.page_break_before = not first
                h._p.append(el("w:bookmarkStart", id=PAGES.index(here) + 1 if here in PAGES else 99, name=mark(here)))
            say(h, m[2], here)
            if len(m[1]) == 1:
                h._p.append(el("w:bookmarkEnd", id=PAGES.index(here) + 1 if here in PAGES else 99))
        elif x.startswith("<summary>"):
            doc.add_heading(x[len("<summary>"):], level=3)
        elif x.strip() and not x.startswith("Written by [scripts/evidence.py]"):       # said once, on the first page
            say(doc.add_paragraph(), x, here)


page(COVER, "cover", first=True)
for f in PAGES:
    page((ROOT / f).read_text(), f)
doc.save(sys.argv[1])
print(sys.argv[1], Path(sys.argv[1]).stat().st_size)
