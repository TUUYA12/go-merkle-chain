import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import src.rag as rag_module

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    rag_module.build_index()
    yield


app = FastAPI(title="Universal Business AI-Assistant", lifespan=lifespan)


class QueryRequest(BaseModel):
    question: str
    role_prompt: str = "Ты — профессиональный корпоративный ИИ-ассистент."
    mode: str = "rag"
    k: int = 4


@app.get("/health")
def health():
    return {
        "status": "ok",
        "chunks_loaded": len(rag_module.knowledge_base),
        "llm_ready": rag_module.llm_client is not None,
    }


@app.post("/reload")
def reload_index():
    count = rag_module.build_index()
    return {"status": "reloaded", "chunks_loaded": count}


@app.post("/ask")
def ask(req: QueryRequest):
    if not req.question.strip():
        raise HTTPException(status_code=400, detail="Пустой запрос")
    answer, sources = rag_module.ask_assistant(
        question=req.question,
        role_prompt=req.role_prompt,
        mode=req.mode,
        k=req.k,
    )
    return {"answer": answer, "sources": sources}
