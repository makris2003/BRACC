"""Answers the same 17 test questions with the final system (v3), to compare it with the baseline.
   Writes eval/answers_v3.jsonl and an empty grading sheet. Continues if interrupted.
   python src/run_answers_v3.py"""
import csv, json, time
from pathlib import Path
from golden import load, read_jsonl
from guard import check_answer
from pipeline import free_models, generate, messages, prepare

log, src = Path("eval/answers_v3.jsonl"), Path("eval/answer_sources_v3.json")
questions = [q for q in load()[0] if q.get("gen")]

saved = json.loads(src.read_text(encoding="utf-8")) if src.exists() else {}      # Phase 1: sources
for q in questions:
    if q["q"] not in saved:
        t = time.time()
        sources, plan, _ = prepare(q["q"])
        saved[q["q"]] = {"sources": sources, "plan": plan, "seconds": round(time.time() - t)}
        src.write_text(json.dumps(saved, ensure_ascii=False), encoding="utf-8")
        print(f"sources for {q['id']} in {saved[q['q']]['seconds']} s, plan: {plan['where']}", flush=True)
free_models()

done = {a["id"] for a in read_jsonl(log)} if log.exists() else set()             # Phase 2: answers
todo = [q for q in questions if q["id"] not in done]
for n, q in enumerate(todo, 1):
    t, s = time.time(), saved[q["q"]]
    text, tokens_in, tokens_out = generate(messages(q["q"], s["sources"], s["plan"]["lang"]))
    text, warnings = check_answer(text, len(s["sources"]))
    rec = {"id": q["id"], "type": q["type"], "q": q["q"], "expected": q["answer"], "answer": text,
           "plan": s["plan"]["where"], "sources": [f"[{i}] {x['source']} {x['ref']}" for i, x in enumerate(s["sources"], 1)],
           "warnings": warnings, "tokens_in": tokens_in, "tokens_out": tokens_out, "seconds": round(time.time() - t)}
    with log.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f"v3 {n}/{len(todo)} {q['id']} in {rec['seconds']} s, {tokens_in}+{tokens_out} tokens", flush=True)

out = Path("eval/grades_v3.csv")
if not out.exists():
    with out.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["id", "type", "question", "expected", "answer", "sources", "correct", "faithful", "note"])
        for a in read_jsonl(log):
            w.writerow([a["id"], a["type"], a["q"], a["expected"], a["answer"], "\n".join(a["sources"]), "", "", ""])