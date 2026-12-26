import asyncio
import json
import logging
from pathlib import Path
from fastapi import APIRouter, UploadFile, File, HTTPException, Header, Request
from pydantic import BaseModel, Field
from fastapi.responses import StreamingResponse
from app.core.config import get_settings
from app.rag.workflow import ask, ask_stream
from app.rag.vectorstore import add_documents 
from app.services.ingestion import load_files, chunk_documents, SUPPORTED
from app.services.audit import write_audit

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api")
settings = get_settings()

class ChatRequest(BaseModel):
    question: str = Field(min_length=2, max_length=3000)


@router.get("/health")
def health():
    return {"status": "ok", "service": settings.app_name}


@router.post("/chat")
def chat(payload: ChatRequest):
    try:
        result = ask(payload.question)
        write_audit(payload.question, result["source_used"], result.get("trace", []))

        return {
            "answer": result["answer"],
            "source_used": result["source_used"],
            "trace": result.get("trace", []),
            "citations": result.get("citations", []),
            "rewritten_query": result.get("current_query", payload.question),

        }

    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/chat/stream")
async def chat_stream(payload: ChatRequest, request: Request):
    async def event_generator():
        try:
            async for event in ask_stream(payload.question):
                if await request.is_disconnected():
                    return

                if event["event"] == "done":
                    data = event["data"]
                    await asyncio.to_thread(
                        write_audit,
                        payload.question,
                        data["source_used"],
                        data.get("trace", []),
                    )

                yield (
                    f"event: {event['event']}\n"
                    f"data: {json.dumps(event['data'], ensure_ascii=False)}\n\n"
                )
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Streaming chat request failed")
            if not await request.is_disconnected():
                yield (
                    "event: error\n"
                    'data: {"message": "Something went wrong while generating the answer."}\n\n'
                )

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )



@router.post("/ingest")
async def ingest(file: UploadFile = File(...), x_admin_key: str = Header(default="")):
    if x_admin_key != settings.admin_api_key:
        raise HTTPException(status_code=401, detail="Invalid admin key")
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in SUPPORTED:
        raise HTTPException(status_code=400, detail=f"Supported: {', '.join(sorted(SUPPORTED))}")
    upload_dir = Path(settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    dest = upload_dir / Path(file.filename).name
    dest.write_bytes(await file.read())
    docs = load_file(dest)
    chunks = chunk_documents(docs)
    ids = add_documents(chunks)
    return {"message": "Document indexed", "file": dest.name, "chunks": len(chunks), "ids_created": len(ids)}