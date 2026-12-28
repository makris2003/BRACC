"""Baseline: κόβει τους νόμους κάθε 1500 χαρακτήρες, αγνοώντας τα άρθρα."""
import json
from pathlib import Path
from parse_laws import DOCS, RAW, join, read_lines, split_articles

SIZE, OVERLAP, MIN_SHARE = 1500, 200, 300
OUT = Path("data/processed/laws_fixed.jsonl")

chunks = []
for d in DOCS:
    text, spans = "", []                                  # πού αρχίζει και τελειώνει κάθε άρθρο
    for a in split_articles(read_lines(RAW / d["file"])):
        start = len(text)
        text += f"{a['ref']}\n{join(a['lines'])}\n"
        spans.append((start, len(text), a["ref"]))
    for n, start in enumerate(range(0, len(text), SIZE - OVERLAP)):
        end = min(start + SIZE, len(text))
        # Ένα chunk "περιέχει" άρθρο αν έχει 300+ χαρακτήρες του ή ολόκληρο το άρθρο
        refs = [r for s, e, r in spans if min(end, e) - max(start, s) >= min(MIN_SHARE, e - s)]
        chunks.append({"chunk_id": f"{d['id']}-fixed-{n}", "source": d["source"], "lang": d["lang"],
                       "ref": refs[0] if refs else "-", "refs": refs, "text": text[start:end]})
        if end == len(text):
            break
with OUT.open("w", encoding="utf-8") as f:
    for c in chunks:
        f.write(json.dumps(c, ensure_ascii=False) + "\n")
print(f"{len(chunks)} chunks σταθερού μεγέθους -> {OUT}")
