"""Συγκρίνει το σύστημα της Μέρας 2 με της Μέρας 3, σε παλιές και σε ΝΕΕΣ ερωτήσεις.
   python src/evaluate_day3.py   -> αργεί την πρώτη φορά (reranker), μετά είναι γρήγορο"""
import csv, json, re, time
from pathlib import Path
from context import build_context
from golden import load, matches, read_jsonl
from pipeline import retrieve

golden, law_map = load()
passages = json.loads(Path("eval/passages.json").read_text(encoding="utf-8"))
SETS = {"dev": [q for q in golden if q["gold"]], "new": read_jsonl("eval/holdout.jsonl")}
flat = lambda t: re.sub(r"\s+", " ", t)

def score(q, sources):
    """article: βρέθηκε το σωστό άρθρο;  passage: υπάρχει στο κείμενο και η παράγραφος που απαντά;"""
    art, pas = [], []
    for i, need in enumerate(q["gold"]):
        right = [s for s in sources if matches(need, s, law_map)]
        art.append(bool(right))
        phrases = passages.get(q["id"], [[]] * len(q["gold"]))[i]
        # στο ATT&CK κάθε τεχνική είναι ένα κομμάτι, άρα αρκεί να βρέθηκε
        pas.append(any(flat(p) in flat(s["text"]) for p in phrases for s in right) if phrases else bool(right))
    return sum(art) / len(art), sum(pas) / len(pas)

rows, details = [], []
for name, questions in SETS.items():
    result = {"Μέρα 2": [], "+ πλάνο": [], "+ πλάνο + άρθρα": []}
    for n, q in enumerate(questions, 1):
        t = time.time()
        old, _ = retrieve(q["q"], plan={"where": "all", "codes": [], "lang": "el"})   # όπως στη Μέρα 2
        new, plan = retrieve(q["q"])
        full = build_context(plan["lang"], new)
        for config, src in zip(result, (old, new, full)):
            a, p = score(q, src)
            size = sum(len(s["text"]) for s in src)
            result[config].append((a, p, size))
            details.append({"set": name, "config": config, "id": q["id"], "type": q["type"], "q": q["q"], "plan": plan["where"],
                            "article": a, "passage": p, "chars": size, "sources": [f"{s['source']} {s['ref']}" for s in src]})
        print(f"{name} {n}/{len(questions)} {q['id']} πλάνο={plan['where']} σε {time.time() - t:.0f} δευτερόλεπτα", flush=True)
    base = result["Μέρα 2"]
    for config, r in result.items():
        up = sum(x[1] > b[1] for x, b in zip(r, base)); down = sum(x[1] < b[1] for x, b in zip(r, base))
        rows.append({"set": name, "config": config, "article": f"{sum(x[0] for x in r) / len(r):.2f}",
                     "passage": f"{sum(x[1] for x in r) / len(r):.2f}", "win/loss": f"+{up}/-{down}",
                     "chars": round(sum(x[2] for x in r) / len(r))})

cols = list(rows[0])
print("\n| " + " | ".join(cols) + " |\n|" + "---|" * len(cols))
for r in rows:
    print("| " + " | ".join(str(r[c]) for c in cols) + " |")
print("\nΌ,τι δεν βρίσκει ακόμα το τελικό σύστημα:")
for d in details:
    if d["config"] == "+ πλάνο + άρθρα" and d["passage"] < 1:
        print(f"  [{d['id']}] {d['q']}  (πλάνο {d['plan']})\n       {d['sources']}")
with open("eval/day3_results.csv", "w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, cols); w.writeheader(); w.writerows(rows)
with open("eval/day3_details.jsonl", "w", encoding="utf-8") as f:
    f.writelines(json.dumps(d, ensure_ascii=False) + "\n" for d in details)
