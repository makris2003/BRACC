"""Lists the questions that a retrieval method got wrong, for error analysis. Run evaluate.py first.
   python src/failures.py "article / dense" """
import sys
from golden import read_jsonl

name = sys.argv[1] if len(sys.argv) > 1 else "article / dense"
for d in read_jsonl("eval/retrieval_details.jsonl"):
    if d["config"] == name and d["recall"] < 1:
        print(f"[{d['id']}] {d['type']}: {d['q']}\n   expected {d['gold']}\n   found {d['top5']}\n")