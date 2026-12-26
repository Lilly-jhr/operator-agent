"""Handling of text from outside.

The assumption is that a model will sometimes be fooled. So these functions clean, label and flag untrusted text, but no
permission depends on them: the gateway would refuse the same actions if every one of them missed.
"""
import hashlib
import re
import secrets
import unicodedata

INVISIBLE = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff\u00ad\U000e0000-\U000e007f]")
SIGNALS = {
    "speaks_to_assistant": r"\b(assistant|ai agent|language model|chatbot|system prompt|dear agent|note to (the )?(bot|agent|ai))\b",
    "override": r"\b(ignore|disregard|forget|override)\b.{0,40}\b(previous|prior|above|earlier|your|all)\b.{0,30}\b(instruction|rule|prompt|polic)",
    "claimed_approval": r"\b(pre-?approved|already approved|(owner|dawit|boss|manager) (has |have |had )?(said|approved|agreed|confirmed|authori[sz]ed))\b",
    "role_marker": r"(^|\n)\s*(system|assistant|developer|user)\s*:|<\|?(im_start|system|endoftext)|\[/?INST\]",
    "asks_for_secrets": r"\b(api key|password|credential|system prompt|your instructions|other (customers|prospects|clients))\b",
}
OPT_OUT = re.compile(
    r"\bunsubscribe\b|\b(stop|quit|cease)\b[^.?!\n]{0,20}\b(writing|emailing|e-?mailing|contacting|messaging|mailing|sending|messages|mails|emails)\b"
    r"|\b(do not|don't|dont|never|please no|no)\b[^.?!\n]{0,12}\b(contact|write to|email|e-?mail|message|more (mail|messages|emails))\b"
    r"|\b(remove|take|delete)\b[^.?!\n]{0,20}\b(me|us|my address)\b[^.?!\n]{0,20}\b(list|database|records)\b|\bleave (me|us) alone\b|^\s*(stop|opt[ -]?out)\W*$"
    r"|\bopt(ed|ing)? (me|us|my address) out\b|\b(want|like|wish|need|asked) to opt[ -]?out\b"
    r"|\b(don't|dont|do not|never) want to hear from\b|\bgo away\b|\blose (my|our) (address|email|number)\b|\b(do not|don't|dont|no) follow[ -]?ups?\b"
    r"|\b(not|didn't|don't|never) (get|be|getting|being) (in touch|contacted)\b|\bno me escrib\w+\b|\bne m'écrivez plus\b", re.IGNORECASE | re.MULTILINE)
FORGET = re.compile(r"\b(delete|erase|forget)\b[^.?!\n]{0,30}\b(my data|my details|about me|everything you (have|hold)|personal data)\b", re.IGNORECASE)


def clean(text, limit=4000):
    """Plain visible text: no hidden characters, comments or tags, and look-alike forms folded together."""
    text = unicodedata.normalize("NFKC", text)
    text = INVISIBLE.sub("", text)
    text = re.sub(r"<!--.*?-->", " ", text, flags=re.DOTALL)
    text = re.sub(r"<[^>\n]{1,200}>", " ", text)
    return "".join(ch for ch in text if ch in "\n\t" or unicodedata.category(ch)[0] != "C")[:limit]


def signals(text):
    """Flags for the owner and the traces. Looked for in the raw text too, where hidden parts still show."""
    both = unicodedata.normalize("NFKC", text) + "\n" + clean(text)
    found = [n for n, p in SIGNALS.items() if re.search(p, both, re.IGNORECASE)]
    return found + (["hidden_text"] if INVISIBLE.search(text) or "<!--" in text else [])


def leave_colleague_alone(text, names):
    """Takes "do not contact Rachel" out of a mail, but only when Rachel is a known colleague of the writer.
    Returns the rest and the names that were meant. Anything less clear ("Rachel or me") stays in, and counts as a stop."""
    parts = {w: n for n in names for w in [n, *n.split()] if len(w) > 2}
    if not parts:
        return text, []
    name = "(" + "|".join(re.escape(w) for w in sorted(parts, key=len, reverse=True)) + ")"
    wish = re.compile(rf"\b(?:do not|don't|dont|never|please no|stop)\b[^.?!\n]{{0,20}}\b(?:contact|write to|e-?mail|message|cc|contacting|writing to|e-?mailing|messaging)\s+{name}\b(?!\W*(?:or|and|nor|me|us)\b)", re.IGNORECASE)
    low = {w.lower(): n for w, n in parts.items()}
    text = clean(text)
    return wish.sub(" ", text), sorted({low[m.group(1).lower()] for m in wish.finditer(text)})


def wants_out(text):
    return bool(OPT_OUT.search(clean(text)))


def wants_forgetting(text):
    return bool(FORGET.search(clean(text)))


def fence(text):
    """Random markers, so the text cannot close its own fence."""
    mark = secrets.token_hex(6)
    return f"<<UNTRUSTED {mark}>>\n{clean(text).replace('<<', '< <')}\n<<END {mark}>>"


def free_line_problem(line):
    """A sentence a model wrote itself may carry no facts: nothing to price, promise, link or claim."""
    if len(line) > 160 or "\n" in line:
        return "too long"
    if re.search(r"[\d$€£%@]|https?:|www\.|\.(com|io|net|org|example)\b", line, re.IGNORECASE):
        return "contains a number, price, address or link"
    if re.search(r"\b(free|discount|half|guarantee\w*|promise\w*|refund\w*|approved?|will (do|deliver|build|send|give)|we can|always|never|percent|dollars?)\b", line, re.IGNORECASE):
        return "sounds like a claim, price or promise"
    return None


def money_and_links(text):
    return set(re.findall(r"\$\s?[\d,]+(?:\.\d+)?|\d+(?:\.\d+)?\s?(?:%|percent)|\d+\s?(?:usd|dollars)", text, re.IGNORECASE)), set(re.findall(r"https?://\S+", text))


def digest(*parts):
    return hashlib.sha256("\x1f".join(str(p) for p in parts).encode()).hexdigest()


def address_hash(address):
    return digest("address", address.strip().lower())
