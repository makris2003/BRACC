"""Answers the test questions with the final system: the 17 questions of the baseline test, and
   eval/extra.jsonl (technique codes, two-part questions, article numbers, things that do not exist).
   Writes eval/answers_v4.jsonl and an empty grading sheet. Continues if interrupted.
   python src/run_answers_pipeline.py"""
import csv, json, time
from pathlib import Path
from golden import load, read_jsonl
from guard import check_answer
from pipeline import free_models, generate, messages, notes, prepare

NAME = "v4"                                  # v1 and v2: baseline with two prompts, v3: first version of the pipeline
log, src = Path(f"eval/answers_{NAME}.jsonl"), Path(f"eval/answer_sources_{NAME}.json")
questions = [q for q in load()[0] if q.get("gen")] + read_jsonl("eval/extra.jsonl")

saved = json.loads(src.read_text(encoding="utf-8")) if src.exists() else {}      # Phase 1: sources
for q in questions:
    if q["q"] not in saved:
        t = time.time()
        sources, plan, removed = prepare(q["q"])
        saved[q["q"]] = {"sources": sources, "plan": plan, "removed": removed, "seconds": round(time.time() - t)}
        src.write_text(json.dumps(saved, ensure_ascii=False), encoding="utf-8")
        print(f"sources for {q['id']} in {saved[q['q']]['seconds']} s, plan: {plan['where']}", flush=True)
free_models()

done = {a["id"] for a in read_jsonl(log)} if log.exists() else set()             # Phase 2: answers
todo = [q for q in questions if q["id"] not in done]
for n, q in enumerate(todo, 1):
    t, s = time.time(), saved[q["q"]]
    warnings, tokens_in, tokens_out = notes(s["plan"], s["removed"]), 0, 0
    text = s["plan"].get("reply")
    if not text:
        text, tokens_in, tokens_out = generate(messages(q["q"], s["sources"], s["plan"]["lang"]))
        text, found = check_answer(text, len(s["sources"]))
        warnings += found
    rec = {"id": q["id"], "type": q["type"], "q": q["q"], "expected": q["answer"], "answer": text,
           "plan": s["plan"]["where"], "sources": [f"[{i}] {x['source']} {x['ref']}" for i, x in enumerate(s["sources"], 1)],
           "warnings": warnings, "tokens_in": tokens_in, "tokens_out": tokens_out, "seconds": round(time.time() - t)}
    with log.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f"{NAME} {n}/{len(todo)} {q['id']} in {rec['seconds']} s, {tokens_in}+{tokens_out} tokens", flush=True)

out = Path(f"eval/grades_{NAME}.csv")
if not out.exists():
    with out.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["id", "type", "question", "expected", "answer", "sources", "correct", "faithful", "note"])
        for a in read_jsonl(log):
            w.writerow([a["id"], a["type"], a["q"], a["expected"], a["answer"], "\n".join(a["sources"]), "", "", ""])