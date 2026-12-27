import sys
from qdrant_client import models
from store import COLLECTION, client, embed

def search(question, k=5, lang=None, source=None):
    must = [models.FieldCondition(key=key, match=models.MatchValue(value=val))
            for key, val in (("lang", lang), ("source", source)) if val]
    hits = client().query_points(COLLECTION, query=embed([question])[0].tolist(), limit=k,
                                 query_filter=models.Filter(must=must) if must else None,
                                 with_payload=True).points
    return [{**h.payload, "score": h.score} for h in hits]

if __name__ == "__main__":
    for h in search(" ".join(sys.argv[1:])):
        print(f"{h['score']:.3f}  {h['source']} | {h['ref']} | {h['title'][:70]}")
