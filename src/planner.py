"""Query routing: decides WHERE to search before searching (laws, ATT&CK, both, or lookup by code).
   Simple keyword rules, not an LLM: they are instant and show the reason for each decision.
   python src/planner.py "What are the mitigations for T1190?" """
import re, sys
from rank import tokenize

# The T can be Latin or Greek: they look the same on screen, but are different characters
CODE = re.compile(r"(?<!\w)[TtΤτ](\d{4})(?:\.(\d{3}))?(?!\d)")

def stems(words):
    return set(tokenize(words))          # same stemmer as BM25: "fine" and "fines" match

LAW = stems("""νόμος νόμου νομοθεσία οδηγία άρθρο πρόστιμο πρόστιμα κύρωση κυρώσεις υποχρέωση υποχρεώσεις
    υποχρεωμένος υποχρεωτικό υποχρεωτικά υποχρεούται οντότητα συμμόρφωση συμμορφώνεται παράβαση αναφέρω
    αναφορά κοινοποίηση κοινοποιώ προθεσμία διοίκηση συμβούλιο εποπτεία
    law laws legal legislation directive regulation regulator article fine fines penalty penalties entity
    entities comply compliance obligation obligations mandatory authority authorities report notify liable nis2""")
ATTACK = stems("""επίθεση επιθέσεις επιτιθέμενος επιτιθέμενοι κακόβουλο κακόβουλου λύτρα κλέβουν χάκερ αντίμετρα
    attack attacks attacker attackers adversary adversaries hacker hackers malware ransomware phishing
    exploit technique techniques mitre mitigation mitigations""")

def make_plan(question):
    words = set(tokenize(CODE.sub(" ", question)))
    codes = [f"T{a}" + (f".{b}" if b else "") for a, b in CODE.findall(question)]
    law, attack = sorted(words & LAW), sorted(words & ATTACK)
    if codes:
        where = "codes+law" if law else "codes"
    elif law and attack:
        where = "both"
    else:
        where = "law" if law else "attack" if attack else "all"
    return {"where": where, "codes": codes, "lang": "el" if re.search("[α-ωά-ώ]", question.lower()) else "en",
            "why": {"law": law, "attack": attack}}

if __name__ == "__main__":
    print(make_plan(" ".join(sys.argv[1:])))