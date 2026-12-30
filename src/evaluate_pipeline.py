"""Measures what routing and article context add to the baseline (dense search + reranker).
   Uses the development questions (dev), a held-out set (new, eval/holdout.jsonl) and questions that name
   an article or an old technique code (lookup, from eval/extra.jsonl).
   python src/evaluate_pipeline.py   -> slow the first time (reranker), fast afterwards"""
import csv, json, re, time
from pathlib import Path
from golden import load, matches, read_jsonl
from pipeline import context_for, retrieve

golden, law_map = load()
passages = json.loads(Path("eval/passages.json").read_text(encoding="utf-8"))
SETS = {"dev": [q for q in golden if q["gold"]], "new": read_jsonl("eval/holdout.jsonl"),
        "lookup": [q for q in read_jsonl("eval/extra.jsonl") if q["id"].startswith("a") and q["gold"]]}
flat = lambda t: re.sub(r"\s+", " ", t)

def score(q, sources):
    """article: was the right article found?  passage: does the text also hold the paragraph that answers?"""
    art, pas = [], []
    for i, need in enumerate(q["gold"]):
        right = [s for s in sources if matches(need, s, law_map)]
        art.append(bool(right))
        phrases = passages.get(q["id"], [[]] * len(q["gold"]))[i]
        # in ATT&CK each technique is one chunk, so finding it is enough
        pas.append(any(flat(p) in flat(s["text"]) for p in phrases for s in right) if phrases else bool(right))
    return sum(art) / len(art), sum(pas) / len(pas)

rows, details = [], []
for name, questions in SETS.items():
    result = {"baseline": [], "+ routing": [], "+ routing + article context": []}
    for n, q in enumerate(questions, 1):
        t = time.time()
        old, _ = retrieve(q["q"], plan={"where": "all", "codes": [], "lang": "el"})   # the baseline: no routing
        new, plan = retrieve(q["q"])
        full = context_for(new, plan)
        for config, src in zip(result, (old, new, full)):
            a, p = score(q, src)
            size = sum(len(s["text"]) for s in src)
            result[config].append((a, p, size))
            details.append({"set": name, "config": config, "id": q["id"], "type": q["type"], "q": q["q"], "plan": plan["where"],
                            "article": a, "passage": p, "chars": size, "sources": [f"{s['source']} {s['ref']}" for s in src]})
        print(f"{name} {n}/{len(questions)} {q['id']} plan={plan['where']} in {time.time() - t:.0f} s", flush=True)
    base = result["baseline"]
    for config, r in result.items():
        up = sum(x[1] > b[1] for x, b in zip(r, base)); down = sum(x[1] < b[1] for x, b in zip(r, base))
        rows.append({"set": name, "config": config, "article": f"{sum(x[0] for x in r) / len(r):.2f}",
                     "passage": f"{sum(x[1] for x in r) / len(r):.2f}", "win/loss": f"+{up}/-{down}",
                     "chars": round(sum(x[2] for x in r) / len(r))})

cols = list(rows[0])
print("\n| " + " | ".join(cols) + " |\n|" + "---|" * len(cols))
for r in rows:
    print("| " + " | ".join(str(r[c]) for c in cols) + " |")
print("\nWhat the final system still does not find:")
for d in details:
    if d["config"] == "+ routing + article context" and d["passage"] < 1:
        print(f"  [{d['id']}] {d['q']}  (plan {d['plan']})\n       {d['sources']}")
with open("eval/pipeline_results.csv", "w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, cols); w.writeheader(); w.writerows(rows)
with open("eval/pipeline_details.jsonl", "w", encoding="utf-8") as f:
    f.writelines(json.dumps(d, ensure_ascii=False) + "\n" for d in details)