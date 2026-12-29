"""Φορτώνει τις ερωτήσεις και ελέγχει αν ένα chunk είναι σωστή πηγή.
   python src/golden.py  -> τυπώνει κάθε ερώτηση με τις πηγές της, για να τις ελέγξεις."""
import json, re
from pathlib import Path

GOLDEN, LAW_MAP = Path("eval/golden.jsonl"), Path("eval/law_map.json")

def read_jsonl(path):
    return [json.loads(l) for l in Path(path).open(encoding="utf-8") if l.strip()]

def build_law_map(laws):
    """Ο Ν. 5160 γράφει στον τίτλο κάθε άρθρου ποιο άρθρο της NIS2 ενσωματώνει."""
    out = {}
    for c in laws:
        if c["source"] != "Ν. 5160/2024" or not c["chunk_id"].endswith("-0"):
            continue                                      # μόνο το πρώτο chunk, εκεί είναι ο τίτλος
        note = re.search(r"\(([^()]*άρθρ[^()]*Οδηγ)", c["text"][:500].replace("\n", " "))
        # μόνο "άρθρο 21" (ολόκληρο άρθρο), όχι "παρ. 1 άρθρου 24" (ένα κομμάτι του)
        for m in re.finditer(r"άρθρ(?:ο|α)\s+(\d+(?:\s*(?:,|και)\s*\d+)*)", note.group(1) if note else ""):
            for n in re.findall(r"\d+", m.group(1)):
                if c["ref"] not in out.setdefault(n, []):
                    out[n].append(c["ref"])
    return out

def matches(need, chunk, law_map):
    """need: 'nis2:23' (σε όποια γλώσσα, ή το αντίστοιχο άρθρο του νόμου) ή 'attack:T1566*'."""
    if "|" in need:                          # "a|b" = αρκεί ένα από τα δύο
        return any(matches(n, chunk, law_map) for n in need.split("|"))
    kind, code = need.split(":")
    refs = chunk.get("refs") or [chunk["ref"]]
    if kind == "law":                        # 'law:45' = μόνο ο ελληνικός νόμος, όταν η NIS2 δεν αρκεί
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
        print(f"Έφτιαξα το {LAW_MAP}. Έλεγξέ το και διόρθωσέ το με το χέρι.\n")
    golden, law_map = load()
    problems = 0
    for q in golden:
        print(f"[{q['id']}] {'OK ' if q['verified'] else '   '}{q['type']}: {q['q']}")
        for need in q["gold"]:
            found = {f"{c['source']} {c['ref']}: {c['title'][:90]}" for c in laws + attack if matches(need, c, law_map)}
            problems += not found
            print("     " + need, "->", "ΔΕΝ ΒΡΕΘΗΚΕ" if not found else "")
            for f in sorted(found):
                print("        ", f)
        # Η φράση-τεκμήριο πρέπει να υπάρχει αυτούσια σε κάποια από τις σωστές πηγές
        for need, quote in zip(q["gold"], q.get("evidence", [])):
            ok = any(norm(quote) in norm(c["text"]) for c in laws + attack if matches(need, c, law_map))
            problems += not ok
            print("     τεκμήριο", "OK:" if ok else "ΔΕΝ ΒΡΕΘΗΚΕ:", quote)
    print(f"\n{len(golden)} ερωτήσεις, {sum(q['verified'] for q in golden)} ελεγμένες, {problems} προβλήματα")