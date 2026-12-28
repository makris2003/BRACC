import json, re, unicodedata, warnings
from pathlib import Path
import pymupdf
from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning

warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)

RAW, OUT = Path("data/raw"), Path("data/processed/laws.jsonl")
MAX_CHARS = 2000

DOCS = [
    {"id": "nis2-en", "file": "nis2_en.html", "source": "NIS2 Directive", "lang": "en",
     "url": "https://eur-lex.europa.eu/eli/dir/2022/2555/oj?locale=en"},
    {"id": "nis2-el", "file": "nis2_el.html", "source": "Οδηγία NIS2", "lang": "el",
     "url": "https://eur-lex.europa.eu/eli/dir/2022/2555/oj?locale=el"},
    {"id": "n5160", "file": "n5160_2024.pdf", "source": "Ν. 5160/2024", "lang": "el",
     "url": "https://cyber.gov.gr/wp-content/uploads/2024/12/"
            "ENOTHTA_5_%CE%9D%CE%9F%CE%9C%CE%9F%CE%98%CE%95%CE%A3%CE%99%CE%91_fek_a_195_2024-5160-2024.pdf"},
]

HEADING = re.compile(r"^(?:Άρθρο|Article)\s+(\d+)(?:\s+([Α-ΩΆΈΉΊΌΎΏ].*))?$")
ANNEX = re.compile(r"^(?:ΠΑΡΑΡΤΗΜΑ|ANNEX)\s+([IVXΙΧ]+)$")
PAGE_HEADER = re.compile(r"ΕΦΗΜΕΡΙ.{0,3}\s+.ΗΣ ΚΥΒΕΡΝΗΣΕΩΣ|^(?:\d+\s+)?Τεύχος\s+.{1,3}\s*\d+/")

def read_lines(path):
    """Γυρνά λίστα από (γραμμή, σελίδα). Στην HTML δεν υπάρχει σελίδα."""
    if path.suffix == ".pdf":
        rows = []
        skipped = []
        for n, page in enumerate(pymupdf.open(path), start=1):
            text = page.get_text()
            broken = sum(ch < " " and ch not in "\n\t\r" for ch in text)
            if broken > 0.05 * len(text):                 # font χωρίς αντιστοίχιση: βγαίνουν σκουπίδια
                skipped.append(n)
                continue
            rows += [(l, n) for l in text.splitlines() if not re.fullmatch(r"\s*9[89]\d\d\s*", l)]  # αριθμοί σελίδας ΦΕΚ
        if skipped:
            print(f"{path.name}: αγνοώ {len(skipped)} σελίδες που δεν διαβάζονται ({skipped[0]}-{skipped[-1]})")
    else:
        soup = BeautifulSoup(path.read_bytes(), "lxml")
        blocks = [p.get_text(" ", strip=True) for p in soup.find_all("p")]
        rows = [(b, None) for b in blocks]
    out = []
    for line, page in rows:
        line = unicodedata.normalize("NFC", line)         # ίδιος τόνος = ίδιος χαρακτήρας
        line = re.sub(r"\s+", " ", line).strip()
        if line.startswith("Παραγγέλλομε τη δημοσίευση"):  # τέλος του νόμου, μετά είναι υπογραφές
            break
        if line and not PAGE_HEADER.search(line):
            out.append((line, page))
    return out

def join(lines):
    text = "\n".join(lines)
    text = re.sub(r"(?<=[a-zα-ωάέήίόύώϊϋΐΰ])-\n(?=[a-zα-ωάέήίόύώϊϋΐΰ])", "", text)  # Κυ-\nβέρνηση
    return re.sub(r"\n(?!\d+\. )", " ", text)             # νέα γραμμή μόνο πριν από "2. "

def split_articles(rows):
    found, cur, last = [], None, 0
    for line, page in rows:
        h, a = HEADING.match(line), ANNEX.match(line)
        n = int(h.group(1)) if h else None
        if h and (n == 1 or last < n <= last + 2):        # μόνο επικεφαλίδες στη σωστή σειρά
            cur = {"ref": f"{line.split()[0]} {n}", "n": n, "page": page,
                   "lines": [h.group(2)] if h.group(2) else []}
            found.append(cur); last = n
        elif a:
            cur = {"ref": line, "n": None, "page": page, "lines": []}
            found.append(cur)
        elif cur:
            cur["lines"].append(line)
    best = {}                                             # ο πίνακας περιεχομένων προηγείται,
    for x in found:                                       # άρα το κανονικό κείμενο είναι το τελευταίο
        best[x["ref"]] = x
    return list(best.values())

def pack(parts, limit):
    """Ενώνει μικρές παραγράφους μέχρι το όριο. Κόβει όποια είναι μόνη της πολύ μεγάλη."""
    out, buf = [], ""
    for p in parts:
        while len(p) > limit:
            cut = max(p.rfind(". ", 0, limit), p.rfind("; ", 0, limit), p.rfind("· ", 0, limit))
            cut = cut + 1 if cut > limit // 2 else limit
            if buf: out.append(buf); buf = ""
            out.append(p[:cut].strip()); p = p[cut:].strip()
        if buf and len(buf) + len(p) > limit:
            out.append(buf); buf = p
        else:
            buf = f"{buf}\n{p}".strip()
    return out + ([buf] if buf else [])

def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    chunks = []
    for d in DOCS:
        arts = split_articles(read_lines(RAW / d["file"]))
        nums = {a["n"] for a in arts if a["n"]}
        if not nums:
            raise SystemExit(f"{d['file']}: κανένα άρθρο, μάλλον είναι λάθος αρχείο")
        missing = sorted(set(range(1, max(nums, default=0) + 1)) - nums)
        before = len(chunks)
        for a in arts:
            if not a["lines"]:
                continue
            parts = join(a["lines"]).split("\n")
            if len(parts) > 1 and len(parts[0]) < 300:    # ό,τι είναι πριν από το "1. "
                title, parts = parts[0], parts[1:]
            else:
                title = a["lines"][0][:150]
            for i, part in enumerate(pack(parts, MAX_CHARS)):
                chunks.append({"chunk_id": f"{d['id']}-{a['ref'].replace(' ', '_')}-{i}",
                               "source": d["source"], "lang": d["lang"], "ref": a["ref"],
                               "title": title, "page": a["page"], "url": d["url"],
                               "text": f"{d['source']}, {a['ref']}: {title}\n{part}"})
        print(f"{d['id']}: {len(nums)} άρθρα, λείπουν {missing or 'κανένα'}, {len(chunks)-before} chunks")
    with OUT.open("w", encoding="utf-8") as f:
        for c in chunks:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")

if __name__ == "__main__":
    main()