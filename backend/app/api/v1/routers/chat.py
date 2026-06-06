import logging
import json

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from starlette.responses import StreamingResponse

from app.core.security import get_current_user_email
from app.services.chat_service import ChatService

router = APIRouter()
logger = logging.getLogger(__name__)


class ChatQueryRequest(BaseModel):
    conversation_id: str | None = None
    query: str


class Citation(BaseModel):
    document_id: str
    chunk_id: str
    source: str


class ChatQueryResponse(BaseModel):
    conversation_id: str
    answer: str
    citations: list[Citation]


@router.post("/query", response_model=ChatQueryResponse)
def chat_query(
    payload: ChatQueryRequest,
    user_email: str = Depends(get_current_user_email),
) -> ChatQueryResponse:
    logger.debug("chat_query called", extra={"user_email": user_email, "conversation_id": payload.conversation_id})
    if not payload.query.strip():
        raise HTTPException(status_code=400, detail="query must not be empty")
    result = ChatService().ask(user_id=user_email, conversation_id=payload.conversation_id, query=payload.query)
    logger.debug("chat_query completed", extra={"conversation_id": result.get("conversation_id", ""), "citations_count": len(result.get("citations", []))})
    return ChatQueryResponse(**result)


@router.get("/stream")
def chat_stream(
    query: str = Query(..., min_length=1),
    conversation_id: str | None = Query(default=None),
    user_email: str = Depends(get_current_user_email),
) -> StreamingResponse:
    logger.debug("chat_stream called", extra={"user_email": user_email, "conversation_id": conversation_id})
    if not query.strip():
        raise HTTPException(status_code=400, detail="query must not be empty")

    result = ChatService().ask_stream(user_id=user_email, conversation_id=conversation_id, query=query)

    def event_stream() -> str:
        logger.debug("chat_stream started", extra={"conversation_id": result.get("conversation_id", "")})
        yield json.dumps({"type": "meta", "conversation_id": result.get("conversation_id", "")}) + "\n"
        for chunk in result.get("stream", []):
            yield json.dumps({"type": "chunk", "delta": chunk}) + "\n"
        yield json.dumps(
            {
                "type": "done",
                "conversation_id": result.get("conversation_id", ""),
                "citations": result.get("citations", []),
            }
        ) + "\n"
        logger.debug("chat_stream completed", extra={"conversation_id": result.get("conversation_id", ""), "citations_count": len(result.get("citations", []))})

    return StreamingResponse(event_stream(), media_type="application/x-ndjson")
