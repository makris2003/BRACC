"""Shared access to the embedding model (BGE-M3) and to the Qdrant database.
   Keeps computed embeddings in data/cache, so that no text is embedded twice."""
import hashlib
from functools import lru_cache
from pathlib import Path
import numpy as np
from qdrant_client import QdrantClient

COLLECTION = "security_docs"
MODEL = "BAAI/bge-m3"
DIM = 1024
CACHE = Path("data/cache/bge-m3.npz")

@lru_cache
def client():
    return QdrantClient(url="http://localhost:6333")

@lru_cache
def model():
    from sentence_transformers import SentenceTransformer
    m = SentenceTransformer(MODEL)
    m.max_seq_length = 1024          # enough for our chunks, and faster
    return m

def embed(texts):
    return model().encode(texts, batch_size=8, normalize_embeddings=True,
                          show_progress_bar=len(texts) > 1)

def _key(text):
    return hashlib.sha1(text.encode("utf-8")).hexdigest()

def _load_cache():
    if CACHE.exists():
        with np.load(CACHE) as z:
            return dict(zip(z["keys"].tolist(), z["vecs"]))
    cache, offset = {}, None         # first run: reuse what Qdrant already has
    if client().collection_exists(COLLECTION):
        while True:
            recs, offset = client().scroll(COLLECTION, limit=200, offset=offset,
                                           with_payload=["text"], with_vectors=True)
            cache.update({_key(r.payload["text"]): np.asarray(r.vector, dtype=np.float32) for r in recs})
            if offset is None:
                break
    print(f"From Qdrant: {len(cache)} ready vectors")
    return cache

def _save_cache(cache):
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    tmp = CACHE.with_name("tmp.npz")  # write to a temporary file first, so an interruption cannot corrupt the cache
    np.savez(tmp, keys=np.array(list(cache)), vecs=np.stack(list(cache.values())))
    tmp.replace(CACHE)

def embed_docs(texts):
    """Like embed, but only computes texts that it has not seen before."""
    cache = _load_cache()
    todo = list(dict.fromkeys(t for t in texts if _key(t) not in cache))
    print(f"{len(texts)} texts, {len(todo)} new to embed")
    for i in range(0, len(todo), 64):               # save every 64 texts, so no work is lost
        part = todo[i:i + 64]
        cache.update(zip(map(_key, part), np.asarray(embed(part), dtype=np.float32)))
        _save_cache(cache)
    if cache and not CACHE.exists():
        _save_cache(cache)
    return np.stack([cache[_key(t)] for t in texts])