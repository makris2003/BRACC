"""FastAPI. Ξεκίνα το από τον φάκελο BRACC:
   python src/api.py   -> μετά άνοιξε http://localhost:8000  (τεκμηρίωση: http://localhost:8000/docs)"""
import json, threading, time
from pathlib import Path
import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field
import store
from guard import check_answer
from pipeline import free_models, messages, prepare, stream

app = FastAPI(title="BRACC", description="Bilingual RAG Assistant for Cybersecurity Compliance")
PAGE = Path(__file__).resolve().parent.parent / "web" / "index.html"
busy = threading.Lock()                      # μία ερώτηση τη φορά: ο υπολογιστής δεν αντέχει δύο LLM

class Question(BaseModel):
    question: str = Field(min_length=3, max_length=500)

def run(question):
    """Στέλνει ένα JSON ανά γραμμή, μόλις είναι έτοιμο: πηγές, κομμάτια απάντησης, τέλος."""
    line = lambda **data: json.dumps(data, ensure_ascii=False) + "\n"
    start = time.time()
    try:
        yield line(type="status", text="searching")
        sources, plan, removed = prepare(question)
        yield line(type="sources", plan=plan["where"], removed=len(removed), seconds=round(time.time() - start),
                   sources=[{k: s[k] for k in ("source", "ref", "title", "url", "page", "text")} for s in sources])
        free_models()
        text = ""
        for piece in stream(messages(question, sources, plan["lang"])):
            text += piece
            yield line(type="token", text=piece)
        text, warnings = check_answer(text, len(sources))
        yield line(type="done", answer=text, warnings=warnings, seconds=round(time.time() - start))
    except Exception as e:                   # η λεπτομέρεια στο τερματικό, όχι στον χρήστη
        print("ΣΦΑΛΜΑ:", repr(e))
        yield line(type="error", text="Something failed. Check that Docker and Ollama are running.")
    finally:
        busy.release()

@app.get("/", include_in_schema=False)
def page():
    return FileResponse(PAGE)

@app.get("/health")
def health():
    try:
        return {"status": "ok", "chunks": store.client().count(store.COLLECTION).count}
    except Exception:
        raise HTTPException(503, "Qdrant is not reachable")

@app.post("/ask")
def ask(q: Question):
    if not busy.acquire(blocking=False):
        raise HTTPException(429, "Another question is being answered. Try again in a few minutes.")
    return StreamingResponse(run(q.question), media_type="application/x-ndjson")

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
