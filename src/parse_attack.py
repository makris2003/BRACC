"""Turns the MITRE ATT&CK STIX file into one chunk per technique, with its tactics and mitigations.
   Reads data/raw/attack.json, skips revoked entries and writes data/processed/attack.jsonl.
   python src/parse_attack.py"""
import json, re
from pathlib import Path

SRC = Path("data/raw/attack.json")
OUT = Path("data/processed/attack.jsonl")

def attack_ref(obj):
    """Returns (code, url), for example ('T1059', 'https://...')."""
    for r in obj.get("external_references", []):
        if r.get("source_name") == "mitre-attack":
            return r["external_id"], r["url"]
    return None, None

def clean(t):
    t = re.sub(r"\(Citation:[^)]*\)", "", t)           # bibliography references
    t = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", t)     # markdown links -> plain text
    return re.sub(r"\s+", " ", t).strip()

objs = json.loads(SRC.read_text(encoding="utf-8"))["objects"]
live = [o for o in objs if not o.get("revoked") and not o.get("x_mitre_deprecated")]
by_id = {o["id"]: o for o in live}

# Which mitigations belong to each technique
mitigations = {}
for o in live:
    if o["type"] == "relationship" and o["relationship_type"] == "mitigates":
        m = by_id.get(o["source_ref"])
        if m:
            mitigations.setdefault(o["target_ref"], []).append(f"{attack_ref(m)[0]} {m['name']}")

chunks = []
for o in live:
    if o["type"] != "attack-pattern":
        continue
    code, url = attack_ref(o)
    tactics = [p["phase_name"] for p in o.get("kill_chain_phases", [])]
    text = (f"{code} {o['name']}\nTactics: {', '.join(tactics)}\n{clean(o['description'])}\n"
            f"Mitigations: {'; '.join(sorted(mitigations.get(o['id'], []))) or 'none listed'}")
    chunks.append({"chunk_id": f"attack-{code}", "source": "MITRE ATT&CK", "lang": "en",
                   "ref": code, "title": o["name"], "url": url, "text": text})

OUT.parent.mkdir(parents=True, exist_ok=True)
with OUT.open("w", encoding="utf-8") as f:
    for c in chunks:
        f.write(json.dumps(c, ensure_ascii=False) + "\n")
print(f"{len(chunks)} techniques -> {OUT}")