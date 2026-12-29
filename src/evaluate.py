"""Compares the retrieval methods on the same questions (recall@5 and MRR@10).
   python src/evaluate.py              -> everything except the reranker (fast)
   python src/evaluate.py --rerank     -> with the reranker (slow the first time)"""
import csv, json, sys
from pathlib import Path
from golden import load, matches, read_jsonl
from rank import Bm25, rerank, rrf
from store import embed, embed_docs

K, POOL = 5, 20      # chosen BEFORE seeing any results, and not tuned

golden, law_map = load()
golden = [q for q in golden if q["gold"]]            # questions without an answer are for the LLM test
unverified = [q["id"] for q in golden if not q["verified"]]
qvecs = embed([q["q"] for q in golden])

attack = read_jsonl("data/processed/attack.jsonl")
sets = {name: read_jsonl(f"data/processed/{f}.jsonl") + attack
        for name, f in (("fixed", "laws_fixed"), ("article", "laws"))}
index = {}
for name, chunks in sets.items():
    texts = [c["text"] for c in chunks]
    index[name] = (chunks, texts, embed_docs(texts), Bm25(texts))

def run(config, qi):
    """Returns chunk positions, from best to worst."""
    which, method = config
    chunks, texts, vecs, bm = index[which]
    question = golden[qi]["q"]
    dense = [int(i) for i in (-(vecs @ qvecs[qi])).argsort(kind="stable")[:POOL]]
    if method == "dense":
        return dense
    if method == "bm25":
        return bm.top(question, POOL)
    if method == "dense+rerank":
        return rerank(question, dense, texts)
    hybrid = rrf([dense, bm.top(question, POOL)], POOL)
    return rerank(question, hybrid, texts) if method == "hybrid+rerank" else hybrid

CONFIGS = [("fixed", "dense"), ("article", "dense"), ("article", "bm25"), ("article", "hybrid")]
if "--rerank" in sys.argv:
    CONFIGS += [("article", "dense+rerank"), ("article", "hybrid+rerank")]

rows, details = [], []
for config in CONFIGS:
    name = " / ".join(config)
    recalls, rrs = [], []
    for qi, q in enumerate(golden):
        ids, chunks = run(config, qi), index[config[0]][0]
        # recall@5: share of the sources the question needs that are in the top 5
        got = [any(matches(n, chunks[i], law_map) for i in ids[:K]) for n in q["gold"]]
        # MRR: 1/position of the first correct chunk
        first = next((p for p, i in enumerate(ids[:10], 1)
                      if any(matches(n, chunks[i], law_map) for n in q["gold"])), None)
        recalls.append(sum(got) / len(got)); rrs.append(1 / first if first else 0)
        details.append({"config": name, "id": q["id"], "type": q["type"], "q": q["q"], "gold": q["gold"],
                        "recall": recalls[-1], "rr": round(rrs[-1], 3),
                        "top5": [f"{chunks[i]['source']} {chunks[i]['ref']}" for i in ids[:K]]})
    row = {"config": name, "recall@5": sum(recalls) / len(recalls), "MRR@10": sum(rrs) / len(rrs)}
    for t in dict.fromkeys(q["type"] for q in golden):
        vals = [r for r, q in zip(recalls, golden) if q["type"] == t]
        row[t] = sum(vals) / len(vals)
    row["_r"] = recalls
    rows.append(row)

base = next(r for r in rows if r["config"] == "article / dense")["_r"]
for r in rows:                                       # questions won or lost against the dense baseline
    r["win/loss"] = f"+{sum(a > b for a, b in zip(r['_r'], base))}/-{sum(a < b for a, b in zip(r['_r'], base))}"
    del r["_r"]
fmt = lambda v: f"{v:.2f}" if isinstance(v, float) else str(v)
cols = list(rows[0])
print("\n| " + " | ".join(cols) + " |\n|" + "---|" * len(cols))
for r in rows:
    print("| " + " | ".join(fmt(r[c]) for c in cols) + " |")
Path("eval").mkdir(exist_ok=True)
with open("eval/retrieval_results.csv", "w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, cols); w.writeheader(); w.writerows({c: fmt(r[c]) for c in cols} for r in rows)
with open("eval/retrieval_details.jsonl", "w", encoding="utf-8") as f:
    f.writelines(json.dumps(d, ensure_ascii=False) + "\n" for d in details)
print(f"\n{len(golden)} questions. One question = {1/len(golden):.3f} of recall@5.")
if unverified:
    print("WARNING: not verified yet:", ", ".join(unverified))