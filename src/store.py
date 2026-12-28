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
    m.max_seq_length = 1024          # αρκεί για τα chunks μας και είναι πιο γρήγορο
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
    cache, offset = {}, None         # πρώτη φορά: παίρνουμε ό,τι έχει ήδη το Qdrant
    if client().collection_exists(COLLECTION):
        while True:
            recs, offset = client().scroll(COLLECTION, limit=200, offset=offset,
                                           with_payload=["text"], with_vectors=True)
            cache.update({_key(r.payload["text"]): np.asarray(r.vector, dtype=np.float32) for r in recs})
            if offset is None:
                break
    print(f"Από το Qdrant: {len(cache)} έτοιμα διανύσματα")
    return cache

def _save_cache(cache):
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    tmp = CACHE.with_name("tmp.npz")  # πρώτα σε προσωρινό αρχείο, για να μη χαλάσει αν διακοπεί
    np.savez(tmp, keys=np.array(list(cache)), vecs=np.stack(list(cache.values())))
    tmp.replace(CACHE)

def embed_docs(texts):
    """Σαν την embed, αλλά υπολογίζει μόνο όσα κείμενα δεν έχει ξαναδεί."""
    cache = _load_cache()
    todo = list(dict.fromkeys(t for t in texts if _key(t) not in cache))
    print(f"{len(texts)} κείμενα, {len(todo)} νέα για embedding")
    for i in range(0, len(todo), 64):               # σώζουμε κάθε 64, για να μη χαθεί δουλειά
        part = todo[i:i + 64]
        cache.update(zip(map(_key, part), np.asarray(embed(part), dtype=np.float32)))
        _save_cache(cache)
    if cache and not CACHE.exists():
        _save_cache(cache)
    return np.stack([cache[_key(t)] for t in texts])