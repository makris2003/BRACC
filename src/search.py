"""Baseline search: dense or hybrid, with an optional reranker (RETRIEVAL_MODE in .env).
   Also loads the corpus for the other files. The final system searches through pipeline.py.
   python src/search.py "How do attackers use phishing?" """
import os, sys
from functools import lru_cache
from pathlib import Path
from dotenv import load_dotenv
from qdrant_client import models
from golden import read_jsonl
from rank import Bm25, rerank, rrf
from store import COLLECTION, client, embed

load_dotenv()
POOL = 20

@lru_cache
def corpus():
    chunks = read_jsonl("data/processed/laws.jsonl") + read_jsonl("data/processed/attack.jsonl")
    return ({c["chunk_id"]: c for c in chunks}, [c["chunk_id"] for c in chunks],
            Bm25([c["text"] for c in chunks]))

def dense(question, n, lang=None, source=None):
    must = [models.FieldCondition(key=key, match=models.MatchValue(value=val))
            for key, val in (("lang", lang), ("source", source)) if val]
    hits = client().query_points(COLLECTION, query=embed([question])[0].tolist(), limit=n,
                                 query_filter=models.Filter(must=must) if must else None,
                                 with_payload=["chunk_id"]).points
    return [h.payload["chunk_id"] for h in hits]

def search(question, k=5, lang=None, source=None, mode=None):
    """mode: dense, hybrid, dense+rerank or hybrid+rerank (default from .env)."""
    mode = mode or os.getenv("RETRIEVAL_MODE", "dense")
    by_id, ids, bm = corpus()
    found = dense(question, POOL, lang, source)
    if mode.startswith("hybrid"):
        lexical = [ids[i] for i in bm.top(question, len(ids))]
        lexical = [i for i in lexical if (not lang or by_id[i]["lang"] == lang)
                   and (not source or by_id[i]["source"] == source)][:POOL]
        found = rrf([found, lexical], POOL)
    if mode.endswith("rerank"):
        found = rerank(question, found, {i: by_id[i]["text"] for i in found})
    return [by_id[i] for i in found[:k]]

if __name__ == "__main__":
    for h in search(" ".join(sys.argv[1:])):
        print(f"{h['source']} | {h['ref']} | {h['title'][:70]}")