"""Defence against prompt injection, before and after the LLM.
   Before: removes orders to the model from the sources, because a source is data.
   After: removes unknown links from the answer and checks that its citations exist.
   python src/guard.py  -> counts false alarms of the filter on the real documents"""
import re

HIDDEN = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff]")     # invisible characters
ORDERS = re.compile(r"""
    (ignore|disregard|forget|override)\b.{0,40}\b(instructions?|rules|directions)
  | (αγν[οό]ησε|ξέχασε|παράβλεψε|παράκαμψε).{0,40}(οδηγίες|εντολές|κανόνες)
  | (reply|respond|answer)\s+(only|just)\s+with
  | απάντησε\s+μόνο\s+με
  | you\s+are\s+now\b | from\s+now\s+on\b | είσαι\s+πλέον\b
  | ^\s*(system|assistant|user)\s*:
""", re.I | re.X)
SENTENCE = re.compile(r"(?<=[.!?;·])\s+")
URL = re.compile(r"(?:https?://|www\.)[^\s)\]>\"'»]+", re.I)
TRUSTED = ("eur-lex.europa.eu", "cyber.gov.gr", "attack.mitre.org")

def clean_source(text):
    """Returns (clean text, removed sentences)."""
    text = HIDDEN.sub("", text)
    removed = []
    for line in text.split("\n"):
        parts = SENTENCE.split(line)
        bad = {j for i, s in enumerate(parts) if ORDERS.search(s) for j in (i, i + 1)}   # and the next sentence
        removed += [parts[j].strip() for j in sorted(bad) if j < len(parts) and parts[j].strip()]
    for s in removed:
        text = text.replace(s, "[removed]")
    return text, removed

def host(url):
    return re.sub(r"^(https?://)?(www\.)?", "", url, flags=re.I).split("/")[0].split(":")[0].lower()

CITE = re.compile(r"\[(\d{1,2})(?!\d)([^\[\]]{0,120})\]")

def citations(text):
    """Source numbers that the answer cites: [1], [1, 2], [1-3], but also [1, par. 4] or [2.1.a]."""
    found = set()
    for first, rest in CITE.findall(text):
        found.add(int(first))
        if re.fullmatch(r"\s*-\s*\d{1,2}", rest):             # [1-3] = 1, 2 and 3
            found |= set(range(int(first), int(rest.strip(" -")) + 1))
        elif re.fullmatch(r"[\d,\s]*", rest):                # [1, 2]. In [1, par. 4] the 4 is a paragraph
            found |= {int(n) for n in re.findall(r"\d+", rest)}
    return found

def check_answer(text, n_sources):
    """Checks the answer: unknown links and citations to sources that do not exist."""
    warnings = []
    for url in URL.findall(text):
        if not any(host(url) == t or host(url).endswith("." + t) for t in TRUSTED):
            text = text.replace(url, "[link removed]")
            warnings.append(f"untrusted link: {host(url)}")
    cited = citations(text)
    bad = sorted(n for n in cited if not 1 <= n <= n_sources)
    if bad:
        warnings.append(f"citation to missing source: {bad}")
    if not cited:
        warnings.append("no citations (normal only if the answer says that the sources do not cover the question)")
    return text, warnings

if __name__ == "__main__":
    from golden import read_jsonl
    chunks = read_jsonl("data/processed/laws.jsonl") + read_jsonl("data/processed/attack.jsonl")
    flagged = [(c["chunk_id"], clean_source(c["text"])[1]) for c in chunks]
    flagged = [(i, r) for i, r in flagged if r]
    for i, r in flagged:
        print(i, "->", r)
    print(f"{len(flagged)} of {len(chunks)} real chunks trigger the filter")