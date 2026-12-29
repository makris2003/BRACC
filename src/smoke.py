"""Quick check that the index works: 6 easy questions, is a correct source in the top 5?
   This is a sanity check, not an evaluation.
   python src/smoke.py"""
from search import search

EN, EL, LAW, ATT = "NIS2 Directive", "Οδηγία NIS2", "Ν. 5160/2024", "MITRE ATT&CK"
CASES = [  # (question, correct sources)
    ("What cybersecurity risk-management measures must entities take?", {(EN, "Article 21"), (EL, "Άρθρο 21"), (LAW, "Άρθρο 15")}),
    ("Μέσα σε πόσο χρόνο πρέπει να αναφερθεί ένα σημαντικό περιστατικό;", {(EN, "Article 23"), (EL, "Άρθρο 23"), (LAW, "Άρθρο 16")}),
    ("Ποιες είναι οι υποχρεώσεις της διοίκησης για την κυβερνοασφάλεια;", {(EN, "Article 20"), (EL, "Άρθρο 20"), (LAW, "Άρθρο 14")}),
    ("How do attackers use phishing to get initial access?", {(ATT, "T1566")}),
    ("Πώς κρυπτογραφούν οι επιτιθέμενοι αρχεία για λύτρα;", {(ATT, "T1486")}),
    ("T1059", {(ATT, "T1059")}),
]
ok = 0
for q, gold in CASES:
    hits = search(q, k=5)
    refs = [f"{h['source']} {h['ref']}" for h in hits]
    hit = any((h["source"], h["ref"].split(".")[0]) in gold for h in hits)
    ok += hit
    print("OK  " if hit else "FAIL", q, "->", refs)
print(f"hit@5: {ok}/{len(CASES)}")