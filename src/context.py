"""Βήμα 2 της Μέρας 3: τι ακριβώς θα διαβάσει το LLM.
   Η αναζήτηση βρίσκει μικρά κομμάτια. Εδώ τα ενώνουμε ξανά σε άρθρα, χωρίς διπλά."""
import re
from functools import lru_cache
from golden import build_law_map
from search import corpus

TOTAL = 11000          # χαρακτήρες συνολικά. Όσο μεγαλώνει, τόσο αργεί το LLM
EXTRA = 2500           # πόσους προσθέτουμε από τα γειτονικά κομμάτια, για καθένα από τα δύο πρώτα άρθρα
PREFER = {"el": ["Ν. 5160/2024", "Οδηγία NIS2", "NIS2 Directive"],
          "en": ["NIS2 Directive", "Ν. 5160/2024", "Οδηγία NIS2"]}

@lru_cache
def tables():
    by_id = corpus()[0]
    article = {}                                             # (πηγή, άρθρο) -> τα chunks του με τη σειρά
    for c in by_id.values():
        article.setdefault((c["source"], c["ref"]), []).append(c)
    to_nis2 = {ref: n for n, refs in build_law_map(by_id.values()).items() for ref in reversed(refs)}
    return article, to_nis2

def topic(c):
    """Ίδιο θέμα = ίδιο κλειδί: το άρθρο 16 του νόμου και το 23 της NIS2 λένε το ίδιο πράγμα."""
    if c["source"] == "MITRE ATT&CK":
        return c["ref"]
    if c["source"] == "Ν. 5160/2024":
        n = tables()[1].get(c["ref"])
        return f"nis2-{n}" if n else f"law-{c['ref']}"
    return "nis2-" + c["ref"].split()[-1]

def body(c):
    return c["text"] if c["source"] == "MITRE ATT&CK" else c["text"].split("\n", 1)[1]

def build_context(question_lang, hits, total=TOTAL, extra=EXTRA):
    article, _ = tables()
    groups = {}
    for h in hits:
        groups.setdefault(topic(h), []).append(h)

    # 1. Από κάθε θέμα κρατάμε μία εκδοχή: αυτή που ταιριάζει στη γλώσσα της ερώτησης
    chosen, used = [], 0
    for hs in groups.values():
        order = PREFER[question_lang]
        src = min((h["source"] for h in hs), key=lambda s: order.index(s) if s in order else 9)
        keep = [h for h in hs if h["source"] == src]
        chunks = article[(src, keep[0]["ref"])]
        picked = set()
        for h in keep:                                       # πρώτα ό,τι βρήκε η αναζήτηση
            i = next(i for i, c in enumerate(chunks) if c["chunk_id"] == h["chunk_id"])
            if used + len(body(h)) <= total or not chosen and not picked:
                picked.add(i); used += len(body(h))
        if picked:
            chosen.append((chunks, picked))

    # 2. Στα δύο πρώτα άρθρα προσθέτουμε και τα γειτονικά κομμάτια, από το πιο κοντινό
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
