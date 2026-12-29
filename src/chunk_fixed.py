"""Baseline for the evaluation: cuts the laws every 1500 characters and ignores the articles.
   Writes data/processed/laws_fixed.jsonl, which evaluate.py compares with the chunks per article.
   python src/chunk_fixed.py"""
import json
from pathlib import Path
from parse_laws import DOCS, RAW, join, read_lines, split_articles

SIZE, OVERLAP, MIN_SHARE = 1500, 200, 300
OUT = Path("data/processed/laws_fixed.jsonl")

chunks = []
for d in DOCS:
    text, spans = "", []                                  # where each article starts and ends
    for a in split_articles(read_lines(RAW / d["file"])):
        start = len(text)
        text += f"{a['ref']}\n{join(a['lines'])}\n"
        spans.append((start, len(text), a["ref"]))
    for n, start in enumerate(range(0, len(text), SIZE - OVERLAP)):
        end = min(start + SIZE, len(text))
        # A chunk "contains" an article if it has 300+ characters of it, or all of it
        refs = [r for s, e, r in spans if min(end, e) - max(start, s) >= min(MIN_SHARE, e - s)]
        chunks.append({"chunk_id": f"{d['id']}-fixed-{n}", "source": d["source"], "lang": d["lang"],
                       "ref": refs[0] if refs else "-", "refs": refs, "text": text[start:end]})
        if end == len(text):
            break
with OUT.open("w", encoding="utf-8") as f:
    for c in chunks:
        f.write(json.dumps(c, ensure_ascii=False) + "\n")
print(f"{len(chunks)} fixed-size chunks -> {OUT}")