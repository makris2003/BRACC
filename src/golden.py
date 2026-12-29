"""Loads the test questions and decides whether a chunk is a correct source for a question.
   python src/golden.py  -> prints each question with its sources, to check them."""
import json, re
from pathlib import Path

GOLDEN, LAW_MAP = Path("eval/golden.jsonl"), Path("eval/law_map.json")

def read_jsonl(path):
    return [json.loads(l) for l in Path(path).open(encoding="utf-8") if l.strip()]

def build_law_map(laws):
    """Law 5160 says in the title of each article which NIS2 article it implements."""
    out = {}
    for c in laws:
        if c["source"] != "Ν. 5160/2024" or not c["chunk_id"].endswith("-0"):
            continue                                      # only the first chunk, it holds the title
        note = re.search(r"\(([^()]*άρθρ[^()]*Οδηγ)", c["text"][:500].replace("\n", " "))
        # only whole articles ("article 21"), not parts of one ("par. 1 of article 24")
        for m in re.finditer(r"άρθρ(?:ο|α)\s+(\d+(?:\s*(?:,|και)\s*\d+)*)", note.group(1) if note else ""):
            for n in re.findall(r"\d+", m.group(1)):
                if c["ref"] not in out.setdefault(n, []):
                    out[n].append(c["ref"])
    return out

def matches(need, chunk, law_map):
    """need: 'nis2:23' (in any language, or the matching article of the Greek law) or 'attack:T1566*'."""
    if "|" in need:                          # "a|b" = either one is enough
        return any(matches(n, chunk, law_map) for n in need.split("|"))
    kind, code = need.split(":")
    refs = chunk.get("refs") or [chunk["ref"]]
    if kind == "law":                        # 'law:45' = only the Greek law, when NIS2 is not enough
        return chunk["source"] == "Ν. 5160/2024" and f"Άρθρο {code}" in refs
    if kind == "attack":
        return any(r == code.rstrip("*") or (code.endswith("*") and r.startswith(code[:-1] + "."))
                   for r in refs)
    ok = {("NIS2 Directive", f"Article {code}"), ("Οδηγία NIS2", f"Άρθρο {code}")}
    ok |= {("Ν. 5160/2024", r) for r in law_map.get(code, [])}
    return any((chunk["source"], r) in ok for r in refs)

def load():
    return read_jsonl(GOLDEN), json.loads(LAW_MAP.read_text(encoding="utf-8"))

if __name__ == "__main__":
    norm = lambda t: re.sub(r"\s+", " ", t)
    laws, attack = read_jsonl("data/processed/laws.jsonl"), read_jsonl("data/processed/attack.jsonl")
    if not LAW_MAP.exists():
        LAW_MAP.write_text(json.dumps(build_law_map(laws), ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"Created {LAW_MAP}. Check it and correct it by hand.\n")
    golden, law_map = load()
    problems = 0
    for q in golden:
        print(f"[{q['id']}] {'OK ' if q['verified'] else '   '}{q['type']}: {q['q']}")
        for need in q["gold"]:
            found = {f"{c['source']} {c['ref']}: {c['title'][:90]}" for c in laws + attack if matches(need, c, law_map)}
            problems += not found
            print("     " + need, "->", "NOT FOUND" if not found else "")
            for f in sorted(found):
                print("        ", f)
        # The evidence phrase must appear word for word in one of the correct sources
        for need, quote in zip(q["gold"], q.get("evidence", [])):
            ok = any(norm(quote) in norm(c["text"]) for c in laws + attack if matches(need, c, law_map))
            problems += not ok
            print("     evidence", "OK:" if ok else "NOT FOUND:", quote)
    print(f"\n{len(golden)} questions, {sum(q['verified'] for q in golden)} verified, {problems} problems")