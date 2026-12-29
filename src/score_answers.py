"""Turns the grades in eval/grades_<name>.csv into percentages: correct, faithful, correct refusals.
   python src/score_answers.py v3"""
import csv, sys

name = sys.argv[1] if len(sys.argv) > 1 else "v1"
text = open(f"eval/grades_{name}.csv", encoding="utf-8-sig", newline="").read()
rows = list(csv.DictReader(text.splitlines(keepends=True), delimiter=";" if ";" in text.split("\n")[0] else ","))
val = lambda r, c: float(r[c].replace(",", ".")) if r[c].strip() else None
empty = [r["id"] for r in rows if val(r, "correct") is None or val(r, "faithful") is None]
if empty:
    sys.exit("Missing grades for: " + ", ".join(empty))
ans, none = [r for r in rows if r["type"] != "none"], [r for r in rows if r["type"] == "none"]
mean = lambda rs, c: sum(val(r, c) for r in rs) / len(rs)
print(f"Correct answers:       {mean(ans, 'correct'):.0%}  ({len(ans)} questions)")
print(f"Faithful to sources:   {mean(ans, 'faithful'):.0%}")
print(f"Correct refusals:      {mean(none, 'correct'):.0%}  ({len(none)} questions)")