"""Query routing: decides WHERE to search before searching (laws, ATT&CK or both), or skips the search
   when the question names a technique code or an article number.
   Simple rules, not an LLM: they are instant and show the reason for each decision.
   python src/planner.py "What are the mitigations for T1190?" """
import json, re, sys
from functools import lru_cache
from pathlib import Path
from rank import tokenize

# The T can be Latin or Greek: they look the same on screen, but are different characters
CODE = re.compile(r"(?<!\w)[TtΤτ](\d{4})(?:\.(\d{3}))?(?!\d)")
PAR = r"(?:παρ(?:άγραφος|αγράφου|άγραφο|\.)?|paragraph|par\.)\s*(\d{1,2})"
ARTICLE = re.compile(rf"""
    (?:{PAR}\s+(?:του\s+|of\s+)?)?                                     # paragraph 4 of
    (?<!\w)(?:articles?|art\.|άρθρ(?:ο|ου|α|ων))\s*
    (\d{{1,3}}(?!\d)(?:\s*(?:,|και|and|&)\s*(?:το\s+)?(?:άρθρο\s+|article\s+)?\d{{1,3}}(?!\d))*)     # article 21, articles 15 and 16
    (?:\s*\((\d{{1,2}})\)|[\s,]+{PAR})?                                # (2), par. 2
""", re.I | re.X)
IS_NIS2 = re.compile(r"nis\s?-?2|οδηγ[ίι]α|directive|2022/2555", re.I)
IS_LAW = re.compile(r"5160|(?<!\w)ν[όο]μο|(?<!\w)ν\.|greek law|\bthe law\b", re.I)
# Article 17 of another law must not become article 17 of NIS2
OTHER_LAW = re.compile(r"gdpr|γκπδ|γενικ\w+ κανονισμ|\bdora\b|\bai act\b|eidas|\bcra\b|σ[ύυ]νταγμα|constitution|(?:ποινικ|αστικ)\w+ κ[ώω]δικ"
                       r"|(?:ν\.|ν[όο]μο[υςσ]?|law)\s*(?!5160)\d{4}|(?:regulation|directive|κανονισμ\w+|οδηγ[ίι]ας?)\s*(?:\([^)]*\)\s*)?(?!2022/2555)\d{4}/\d+", re.I)
RENAMED = Path("data/processed/attack_renamed.json")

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

@lru_cache
def renamed_codes():
    return json.loads(RENAMED.read_text(encoding="utf-8")) if RENAMED.exists() else {}

def with_current_codes(question):
    """Old codes confuse the LLM: "T1086" becomes "T1059.001 (old code: T1086)"."""
    def swap(m):
        code = f"T{m.group(1)}" + (f".{m.group(2)}" if m.group(2) else "")
        return f"{renamed_codes()[code]} (old code: {code})" if code in renamed_codes() else m.group()
    return CODE.sub(swap, question)

def find_articles(question, lang):
    """Articles that the question names: a list of [source, number, paragraph or None]."""
    if OTHER_LAW.search(question):
        return []
    nis2, law = bool(IS_NIS2.search(question)), bool(IS_LAW.search(question))
    sources = ["Οδηγία NIS2" if lang == "el" else "NIS2 Directive"] if nis2 or not law else []
    sources += ["Ν. 5160/2024"] if law or not nis2 else []               # not said which one: give both
    out = []
    for m in ARTICLE.finditer(question):
        numbers = [int(n) for n in re.findall(r"\d+", m.group(2))]
        paragraph = next((int(g) for g in (m.group(1), m.group(3), m.group(4)) if g), None)
        out += [[s, n, paragraph if len(numbers) == 1 else None] for n in numbers for s in sources]
    return [a for i, a in enumerate(out) if a not in out[:i]]

def make_plan(question):
    words = set(tokenize(ARTICLE.sub(" ", CODE.sub(" ", question))))
    asked = [f"T{a}" + (f".{b}" if b else "") for a, b in CODE.findall(question)]
    renamed = {c: renamed_codes()[c] for c in asked if c in renamed_codes()}
    codes = list(dict.fromkeys(renamed.get(c, c) for c in asked))
    lang = "el" if re.search("[α-ωά-ώ]", question.lower()) else "en"
    articles = find_articles(question, lang)
    law, attack = sorted(words & LAW), sorted(words & ATTACK)
    if codes:
        where = "codes+law" if law and not articles else "codes"
    elif articles:
        where = "article+attack" if attack else "article"
    elif law and attack:
        where = "both"
    else:
        where = "law" if law or ARTICLE.search(question) else "attack" if attack else "all"
    return {"where": where, "codes": codes, "renamed": renamed, "articles": articles, "lang": lang,
            "why": {"law": law, "attack": attack}}

if __name__ == "__main__":
    print(make_plan(" ".join(sys.argv[1:])))