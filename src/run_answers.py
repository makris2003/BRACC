"""Answers the test questions with the baseline system, to compare the prompts v1 and v2.
   Writes eval/answers_<prompt>.jsonl and an empty grading sheet. Continues if interrupted.
   python src/run_answers.py v1"""
import csv, gc, json, os, sys, time
from pathlib import Path
import rank, store
from ask import answer
from golden import load, read_jsonl
from search import search

name = sys.argv[1] if len(sys.argv) > 1 else "v1"
log, src = Path(f"eval/answers_{name}.jsonl"), Path("eval/answer_sources.json")
mode = os.getenv("RETRIEVAL_MODE", "dense")
done = {a["id"] for a in read_jsonl(log)} if log.exists() else set()
questions = [q for q in load()[0] if q.get("gen")]

# Phase 1: find the sources once, so that every prompt gets exactly the same ones
saved = json.loads(src.read_text(encoding="utf-8")) if src.exists() else {}
if saved.get("mode") != mode:
    saved = {"mode": mode, "hits": {}}
for q in questions:
    if q["q"] not in saved["hits"]:
        t = time.time()
        saved["hits"][q["q"]] = search(q["q"])
        print(f"sources for {q['id']} in {time.time() - t:.0f} s", flush=True)
src.write_text(json.dumps(saved, ensure_ascii=False), encoding="utf-8")
store.model.cache_clear(); rank.reranker.cache_clear(); gc.collect()      # free RAM for the LLM

# Phase 2: the LLM answers
todo = [q for q in questions if q["id"] not in done]
for n, q in enumerate(todo, 1):
    t, hits = time.time(), saved["hits"][q["q"]]
    rec = {"id": q["id"], "type": q["type"], "q": q["q"], "expected": q["answer"],
           "answer": answer(q["q"], hits, name), "prompt": name, "mode": mode,
           "sources": [f"[{i}] {h['source']} {h['ref']}" for i, h in enumerate(hits, 1)],
           "texts": [h["text"] for h in hits], "seconds": round(time.time() - t)}
    with log.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f"{name} {n}/{len(todo)} {q['id']} in {rec['seconds']} s", flush=True)

out = Path(f"eval/grades_{name}.csv")
if not out.exists():                                             # never overwrite existing grades
    with out.open("w", newline="", encoding="utf-8-sig") as f:   # ; and BOM: opens correctly in Greek Excel
        w = csv.writer(f, delimiter=";")
        w.writerow(["id", "type", "question", "expected", "answer", "sources", "correct", "faithful"])
        for a in read_jsonl(log):
            w.writerow([a["id"], a["type"], a["q"], a["expected"], a["answer"], "\n".join(a["sources"]), "", ""])