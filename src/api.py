"""Web service (FastAPI): serves the demo page and streams answers with their sources.
   python src/api.py   -> then open http://localhost:8000  (API documentation: http://localhost:8000/docs)"""
import json, threading, time
from pathlib import Path
from typing import Annotated
import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, StringConstraints
from starlette.requests import ClientDisconnect
import store
from guard import check_answer, clean_links
from pipeline import free_models, messages, notes, prepare, stream
from search import corpus

app = FastAPI(title="BRACC", description="Bilingual RAG Assistant for Cybersecurity Compliance")
PAGE = Path(__file__).resolve().parent.parent / "web" / "index.html"
busy = threading.Lock()                      # one question at a time: the computer cannot run two LLM answers

class Question(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]

class Answer(StreamingResponse):
    """Frees the lock whatever happens, also when the user closes the page before or during the answer."""
    def __init__(self, lines):
        super().__init__(lines, media_type="application/x-ndjson")
        self.lines = lines
    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        except ClientDisconnect:
            pass
        finally:
            self.lines.close()               # also stops the LLM
            busy.release()

def whole_words(pieces):
    """Joins pieces up to the next space, so that a link is checked before any part of it is shown."""
    wait = ""
    for piece in pieces:
        wait += piece
        cut = max(wait.rfind(" "), wait.rfind("\n")) + 1
        if cut:
            yield wait[:cut]
            wait = wait[cut:]
    if wait:
        yield wait

def run(question):
    """Sends one JSON object per line as soon as it is ready: sources, pieces of the answer, end."""
    line = lambda **data: json.dumps(data, ensure_ascii=False) + "\n"
    start = time.time()
    try:
        yield line(type="status", text="searching")
        sources, plan, removed = prepare(question)
        yield line(type="sources", plan=plan["where"], removed=len(removed), seconds=round(time.time() - start),
                   sources=[{k: s[k] for k in ("source", "ref", "title", "url", "page", "text")} for s in sources])
        text, warnings = plan.get("reply", ""), notes(plan, removed)
        if not text:
            free_models()
            for piece in whole_words(stream(messages(question, sources, plan["lang"]))):
                text += piece
                yield line(type="token", text=clean_links(piece)[0])
            text, found = check_answer(text, len(sources))
            warnings += found
        yield line(type="done", answer=text, warnings=warnings, seconds=round(time.time() - start))
    except Exception as e:                   # details go to the terminal, not to the user
        print("ERROR:", repr(e))
        yield line(type="error", text="Something failed. Check that Docker and Ollama are running.")

@app.get("/", include_in_schema=False)
def page():
    return FileResponse(PAGE)

@app.get("/health")
def health():
    try:
        stored = store.client().count(store.COLLECTION).count
    except Exception:
        raise HTTPException(503, "Qdrant is not reachable")
    if stored != len(corpus()[0]):
        raise HTTPException(503, "The database does not match data/processed. Run: python src/index.py")
    return {"status": "ok", "chunks": stored}

@app.post("/ask")
def ask(q: Question):
    if not busy.acquire(blocking=False):
        raise HTTPException(429, "Another question is being answered. Try again in a few minutes.")
    return Answer(run(q.question))

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)