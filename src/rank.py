"""Ranking methods that do not need the database: BM25, Reciprocal Rank Fusion and the reranker.
   Reranker scores are kept in data/cache, so that no pair is scored twice."""
import hashlib, json, re, unicodedata
from functools import lru_cache
from pathlib import Path
import snowballstemmer
from rank_bm25 import BM25Okapi

RERANKER = "BAAI/bge-reranker-v2-m3"
RERANK_CACHE = Path("data/cache/rerank.json")
EL, EN = snowballstemmer.stemmer("greek"), snowballstemmer.stemmer("english")
TOKEN = re.compile(r"[tm]\d{4}(?:\.\d{3})?|\w+")      # T1059.001 stays one token

def tokenize(text):
    text = unicodedata.normalize("NFD", text.lower())
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).replace("ς", "σ")
    return [EL.stemWord(w) if re.search("[α-ω]", w) else EN.stemWord(w) for w in TOKEN.findall(text)]

class Bm25:
    def __init__(self, texts):
        self.index = BM25Okapi([tokenize(t) for t in texts])
    def top(self, question, n):
        scores = self.index.get_scores(tokenize(question))
        return [int(i) for i in scores.argsort(kind="stable")[::-1][:n] if scores[i] > 0]

def rrf(rankings, n, k=60):
    """Reciprocal Rank Fusion: each list gives 1/(k+position) to each result."""
    score = {}
    for ranking in rankings:
        for pos, i in enumerate(ranking, 1):
            score[i] = score.get(i, 0) + 1 / (k + pos)
    return sorted(score, key=score.get, reverse=True)[:n]

@lru_cache
def reranker():
    from sentence_transformers import CrossEncoder
    return CrossEncoder(RERANKER, max_length=1024)

def rerank(question, ids, texts):
    """Reads each (question, chunk) pair again and sorts the chunks from scratch."""
    cache = json.loads(RERANK_CACHE.read_text()) if RERANK_CACHE.exists() else {}
    key = {i: hashlib.sha1(f"{question}\0{texts[i]}".encode("utf-8")).hexdigest() for i in ids}
    todo = [i for i in ids if key[i] not in cache]
    if todo:
        scores = reranker().predict([(question, texts[i]) for i in todo], batch_size=4,
                                    show_progress_bar=False)
        cache.update({key[i]: float(s) for i, s in zip(todo, scores)})
        RERANK_CACHE.parent.mkdir(parents=True, exist_ok=True)
        RERANK_CACHE.write_text(json.dumps(cache))
    return sorted(ids, key=lambda i: cache[key[i]], reverse=True)