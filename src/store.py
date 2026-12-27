from functools import lru_cache
from qdrant_client import QdrantClient

COLLECTION = "security_docs"
MODEL = "BAAI/bge-m3"
DIM = 1024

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
