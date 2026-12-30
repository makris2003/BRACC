"""Decides exactly what the LLM will read.
   Search finds small chunks. This file joins them back into articles and removes duplicates."""
import re
from functools import lru_cache
from golden import build_law_map
from search import corpus

TOTAL = 11000          # characters in total. The larger it is, the slower the LLM
EXTRA = 2500           # characters added from neighbouring chunks, for each of the first two articles
LAW = "Ν. 5160/2024"
PREFER = {"el": [LAW, "Οδηγία NIS2", "NIS2 Directive"],
          "en": ["NIS2 Directive", LAW, "Οδηγία NIS2"]}

@lru_cache
def tables():
    by_id = corpus()[0]
    article = {}                                             # (source, article) -> its chunks in order
    for c in by_id.values():
        article.setdefault((c["source"], c["ref"]), []).append(c)
    to_nis2 = {ref: n for n, refs in build_law_map(by_id.values()).items() for ref in reversed(refs)}
    return article, to_nis2

def topic(c):
    """Same topic = same key: article 16 of the law and article 23 of NIS2 say the same thing."""
    if c["source"] == "MITRE ATT&CK":
        return c["ref"]
    if c["source"] == LAW:
        n = tables()[1].get(c["ref"])
        return f"nis2-{n}" if n else f"law-{c['ref']}"
    return "nis2-" + c["ref"].split()[-1]

def body(c):
    return c["text"] if c["source"] == "MITRE ATT&CK" else c["text"].split("\n", 1)[1]

def find_article(source, number, paragraph=None):
    """The chunk where an article starts, or the one that holds the given paragraph. None if there is no such article."""
    word = "Article" if source == "NIS2 Directive" else "Άρθρο"
    chunks = tables()[0].get((source, f"{word} {number}"), [])
    for c in chunks:
        if paragraph and re.search(rf"^{paragraph}\. ", body(c), re.M):
            return c
    return chunks[0] if chunks else None

def build_context(question_lang, hits, total=TOTAL, extra=EXTRA, merge=True):
    """merge=False keeps the articles that the user asked for by number, even if two of them say the same."""
    article, _ = tables()
    groups = {}
    for h in hits:
        groups.setdefault(topic(h) if merge else (h["source"], h["ref"]), []).append(h)

    # 1. Keep one version of each topic: the one that fits the language of the question
    chosen, used = [], 0
    for hs in groups.values():
        order = PREFER[question_lang]
        src = min((h["source"] for h in hs), key=lambda s: order.index(s) if s in order else 9)
        keep = [h for h in hs if h["source"] == src]
        chunks = article[(src, keep[0]["ref"])]
        picked = set()
        for h in keep:                                       # first, what the search found
            i = next(i for i, c in enumerate(chunks) if c["chunk_id"] == h["chunk_id"])
            if used + len(body(h)) <= total or not chosen and not picked:
                picked.add(i); used += len(body(h))
        if picked:
            chosen.append((chunks, picked))

    # 2. Add the neighbouring chunks of the first two articles, nearest first
    for chunks, picked in chosen[:2]:
        left = extra
        for i in sorted(set(range(len(chunks))) - picked, key=lambda i: (min(abs(i - p) for p in picked), i)):
            n = len(body(chunks[i]))
            if n <= left and used + n <= total:
                picked.add(i); used += n; left -= n

    sources = []
    for chunks, picked in chosen:
        ids, text = sorted(picked), ""
        for a, i in enumerate(ids):
            text += ("\n[...]\n" if a and i != ids[a - 1] + 1 else "\n" if a else "") + body(chunks[i])
        c = chunks[ids[0]]
        sources.append({"source": c["source"], "ref": c["ref"], "title": c["title"], "lang": c["lang"],
                        "url": c["url"], "page": c.get("page"), "text": text,
                        "complete": len(ids) == len(chunks)})
    return sources