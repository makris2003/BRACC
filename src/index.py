"""Builds the Qdrant collection from scratch: embeds every chunk and stores it with its metadata.
   Run it after parse_laws.py and parse_attack.py.
   python src/index.py"""
import json, uuid
from pathlib import Path
from qdrant_client import models
from store import COLLECTION, DIM, client, embed_docs

chunks = [json.loads(l) for f in ("laws", "attack")
          for l in Path(f"data/processed/{f}.jsonl").open(encoding="utf-8")]
print(f"{len(chunks)} chunks to embed")
vectors = embed_docs([c["text"] for c in chunks])

db = client()
if db.collection_exists(COLLECTION):
    db.delete_collection(COLLECTION)
db.create_collection(COLLECTION, vectors_config=models.VectorParams(
    size=DIM, distance=models.Distance.COSINE))
for field in ("source", "lang", "ref"):
    db.create_payload_index(COLLECTION, field, models.PayloadSchemaType.KEYWORD)

points = [models.PointStruct(id=str(uuid.uuid5(uuid.NAMESPACE_URL, c["chunk_id"])),
                             vector=v.tolist(), payload=c) for c, v in zip(chunks, vectors)]
for i in range(0, len(points), 100):
    db.upsert(COLLECTION, points[i:i + 100], wait=True)
print("In the database:", db.count(COLLECTION).count)