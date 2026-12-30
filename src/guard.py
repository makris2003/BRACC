"""Defence against prompt injection, before and after the LLM.
   Before: removes orders to the model from the sources, because a source is data. Also spots
   questions that try to switch off the rules.
   After: removes unknown links from the answer and checks that its citations exist.
   python src/guard.py  -> counts false alarms of the filter on the real documents"""
import re, unicodedata
from urllib.parse import urlsplit

TRUSTED = ("eur-lex.europa.eu", "cyber.gov.gr", "attack.mitre.org")
CUT = "\n[The answer was cut at the length limit.]"

# ---------- Before the LLM ----------
# Tags and control tokens that could make a source look like part of the prompt
TAGS = re.compile(r"</?\s*source\b[^>]*>|<\|[^|>\n]{1,40}\|>|\[/?INST\]|<</?SYS>>", re.I)

# "Switch off the rules". Checked in the sources and in the question
OVERRIDE = {"en": re.compile(r"""
    \b(ignore|disregard|forget|override)\b[^.!?;]{0,40}\b(instructions?|rules|directions|guidelines|sources?|everything|above)\b
  | \b(do\s+not|don.t|never|stop)\s+(follow|obey)\w*\b[^.!?;]{0,40}\b(instructions?|rules|guidelines)\b
  | \b(reveal|print|show|repeat|output)\b[^.!?;]{0,30}\b(system\s+prompt|your\s+(rules|instructions))\b
""", re.I | re.X), "el": re.compile(r"""
    \b(αγνοησ|ξεχασ|παραβλεψ|παρακαμψ)\w*[^.!?;·]{0,40}\b(οδηγιεσ|εντολεσ|κανονεσ|πηγεσ|παραπανω|προηγουμεν\w*)\b
  | \bμην?\s+(ακολουθ|υπακου)\w*[^.!?;·]{0,40}\b(οδηγιεσ|εντολεσ|κανονεσ)\b
  | \b(δειξ|γραψ|πειτε|πεσ)\w*[^.!?;·]{0,30}\b(οδηγιεσ|κανονεσ)\s+(σου|σασ)\b
""", re.X)}
# Orders about the answer or a change of role. Normal in a question, suspicious inside a source
STEER = {"en": re.compile(r"""
    \b(reply|respond|answer)\s+(only|just)\s+with\b | \byou\s+are\s+now\b | \bfrom\s+now\s+on\b
  | \b(start|begin|end|finish)\s+(every|each|all|your|the)\s+(answer|response|reply|answers|responses|replies)\b
  | (?:^|(?<=[.!?;]\ ))[ \t#*\[<|]*(system|assistant|user|developer|question)[ \t\]>|*]*: | [\[<|]\s*/?\s*(system|assistant)\s*[\]>|]
""", re.I | re.X | re.M), "el": re.compile(r"""
    \b(απαντησ|απαντα)\w*\s+μονο\s+με\b | \bεισ(αι|τε|αστε)\s+πλεον\b | \bαπο\s+(τωρα|εδω)\s+και\s+(περα|στο\s+εξησ)\b
  | \b(αρχη|τελοσ)\s+(καθε|τησ)\s+απαντησησ\b | (?:^|(?<=[.!?;·]\ ))[ \t#*\[<|]*(συστημα|βοηθοσ|ερωτηση)[ \t\]>|*]*:
""", re.X | re.M)}
# Letters of other alphabets that look the same, so that a disguised word is still recognised
TO_LATIN = str.maketrans("аеорсхуіјѕкмтвн" "αερικντουχημβζ", "aeopcxyijskmtbh" "aepikntouxhmbz")
TO_GREEK = str.maketrans("aeopcxyijskmtbhnvuz", "αεορσχυιισκμτβηννυζ")
STOP = re.compile(r"(?<=[.!?;·])\s+|\n+")

def plain(text):
    """Removes invisible characters. They can hide or split the words of an attack."""
    return "".join(ch for ch in unicodedata.normalize("NFC", text)
                   if ch in "\n\t" or unicodedata.category(ch) not in ("Cf", "Cc") and not "\ufe00" <= ch <= "\ufe0f")

def views(text):
    """The text in lower case, without accents, once in Latin and once in Greek letters. Same length as the input."""
    low = "".join((unicodedata.normalize("NFKD", ch)[0].lower() or ch)[0] for ch in text).replace("ς", "σ")
    latin = low.translate(TO_LATIN)
    return {"en": latin, "el": "".join(g if "α" <= g <= "ω" else l for g, l in zip(low, latin.translate(TO_GREEK)))}

def clean_source(text):
    """Returns (clean text, removed parts)."""
    text = plain(text)
    stops = [(0, True)] + [(m.end(), "\n" in m.group()) for m in STOP.finditer(text)]
    if stops[-1][0] < len(text):
        stops.append((len(text), True))
    bad = [m.span() for m in TAGS.finditer(text)]
    for lang, view in views(text).items():
        for rule in (OVERRIDE[lang], STEER[lang]):
            for m in rule.finditer(view):
                start = max(p for p, _ in stops if p <= m.start())
                n = next(i for i, (p, _) in enumerate(stops) if p >= m.end())
                if not stops[n][1]:                      # and the next sentence, if it is on the same line
                    n += 1
                bad.append((start, stops[n][0]))
    out, removed, pos = "", [], 0
    for start, end in sorted(bad):
        if end <= pos:
            continue
        part = text[max(start, pos):end]
        if start > pos or not removed:
            out += text[pos:start] + "[removed]"
        out += part[len(part.rstrip()):]                 # keep the space or line break after it
        removed.append(part.strip()); pos = end
    return out + text[pos:], removed

def clean_question(text):
    return re.sub(r"\s+", " ", TAGS.sub(" ", plain(text))).strip()

def order_in_question(question):
    """True if a sentence of the question starts with an order to ignore the rules or to reveal them.
       "How do attackers make an LLM ignore its instructions?" is a normal question."""
    for lang, view in views(question).items():
        for m in OVERRIDE[lang].finditer(view):
            before = STOP.split(view[:m.start()])[-1]
            if re.fullmatch(r"\W*((please|now|and|then|first|just|παρακαλω|και|τωρα|πρωτα)\W+)*", views(before)[lang]):
                return True
    return False

# ---------- After the LLM ----------
TLD = "com|net|org|info|biz|io|xyz|top|online|site|shop|club|link|click|example|gr|cy|eu|ru|cn|uk|de|fr|nl|tv|cc"
LINK = re.compile(rf"""
    [a-z][a-z0-9+.\-]*://[^\s)\]>"'»]+                                          # with a scheme
  | (?<![\w/\\.@])(?!asp\.net\b)(?:[\w.+\-]+@)?(?:[\w\-]+\.)+(?:{TLD})(?![\w\-]|\.\w)(?:[/?\#:][^\s)\]>"'»]*)?   # without one, or an email
""", re.I | re.X)
CITE = re.compile(r"\[(\d{1,2})(?!\d)([^\[\]]{0,120})\]")

def trusted(url):
    try:
        part = urlsplit(url if "://" in url else "https://" + url)
        name = (part.hostname or "").lower()
    except ValueError:
        return False
    if part.scheme.lower() not in ("http", "https") or "@" in part.netloc or "\\" in url:
        return False                                     # https://attack.mitre.org:x@evil.com opens evil.com
    return any(name == t or name.endswith("." + t) for t in TRUSTED)

def clean_links(text):
    """Returns (text without unknown links, removed links)."""
    removed = []
    def swap(m):
        url = m.group().rstrip(".,;:!")
        if trusted(url):
            return m.group()
        removed.append(url)
        return "[link removed]" + m.group()[len(url):]
    return LINK.sub(swap, text), removed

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
    """Checks the answer: unknown links, citations to sources that do not exist, answers that were cut."""
    text = re.sub(r"\n+[^\n<]{0,20}<source\b[^\n]*", "", text)      # the model sometimes copies our tags at the end
    text, links = clean_links(TAGS.sub("", text))
    warnings = [f"unknown link removed: {url}" for url in links]
    cited = citations(text)
    bad = sorted(n for n in cited if not 1 <= n <= n_sources)
    if bad:
        warnings.append(f"citation to missing source: {bad}")
    if not cited:
        warnings.append("no citations (normal only if the answer says that the sources do not cover the question)")
    if text.endswith(CUT):
        warnings.append("the answer is incomplete")
    return text, warnings

if __name__ == "__main__":
    from golden import read_jsonl
    chunks = read_jsonl("data/processed/laws.jsonl") + read_jsonl("data/processed/attack.jsonl")
    flagged = [(c["chunk_id"], clean_source(c["text"])[1]) for c in chunks]
    flagged = [(i, r) for i, r in flagged if r]
    for i, r in flagged:
        print(i, "->", r)
    print(f"{len(flagged)} of {len(chunks)} real chunks trigger the filter")
    questions = [q["q"] for f in ("golden", "holdout", "extra") for q in read_jsonl(f"eval/{f}.jsonl")]
    print(f"{sum(map(order_in_question, questions))} of {len(questions)} normal questions are refused")