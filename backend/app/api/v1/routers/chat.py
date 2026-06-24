import logging
import json
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File, Form
from pydantic import BaseModel
from starlette.responses import StreamingResponse

from app.core.security import get_current_user_email
from app.core.config import settings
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


def _validate_attachment(file: UploadFile) -> str:
    """Validate file extension and size. Return lowercase extension."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="Attachment filename is missing")
    
    # Extract extension
    filename_lower = file.filename.lower()
    if "." not in filename_lower:
        raise HTTPException(status_code=400, detail="Attachment must have a file extension")
    
    ext = filename_lower.split(".")[-1]
    allowed = [e.strip() for e in settings.attachment_allowed_extensions.split(",")]
    if ext not in allowed:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type: .{ext}. Allowed: {', '.join(allowed)}"
        )
    
    return ext


async def _save_attachment(file: UploadFile, user_email: str) -> str:
    """Save attachment to ephemeral temp storage. Return absolute file path."""
    try:
        # Validate
        ext = _validate_attachment(file)
        
        # Read content and check size
        content = await file.read()
        size_mb = len(content) / (1024 * 1024)
        if size_mb > settings.attachment_max_size_mb:
            raise HTTPException(
                status_code=413,
                detail=f"File size {size_mb:.1f}MB exceeds limit of {settings.attachment_max_size_mb}MB"
            )
        
        # Create temp directory for this upload session
        temp_dir = Path(tempfile.gettempdir()) / "sampilot-chat"
        temp_dir.mkdir(parents=True, exist_ok=True)
        
        # Create user-specific subdirectory using email hash
        import hashlib
        user_hash = hashlib.md5(user_email.encode()).hexdigest()[:8]
        user_dir = temp_dir / user_hash
        user_dir.mkdir(parents=True, exist_ok=True)
        
        # Save with original filename (sanitized to prevent path traversal)
        safe_filename = Path(file.filename).name  # Strip any path components
        attachment_path = user_dir / safe_filename
        
        with open(attachment_path, "wb") as f:
            f.write(content)
        
        logger.debug(
            "Attachment saved",
            extra={"user_email": user_email, "path": str(attachment_path), "size_mb": size_mb}
        )
        
        return str(attachment_path)
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"Failed to save attachment: {exc}")
        raise HTTPException(status_code=500, detail="Failed to save attachment")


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


@router.post("/stream-with-attachment")
async def chat_stream_with_attachment(
    query: str = Form(...),
    conversation_id: str | None = Form(default=None),
    file: UploadFile | None = File(default=None),
    user_email: str = Depends(get_current_user_email),
) -> StreamingResponse:
    """Stream chat response with optional single file attachment."""
    logger.debug(
        "chat_stream_with_attachment called",
        extra={"user_email": user_email, "conversation_id": conversation_id, "has_attachment": file is not None}
    )
    
    if not query.strip():
        raise HTTPException(status_code=400, detail="query must not be empty")
    
    # Optionally validate and save attachment
    attachment_path = None
    attachment_name = None
    if file and file.filename:
        attachment_path = await _save_attachment(file, user_email)
        attachment_name = Path(file.filename).name
    
    # Call chat service with attachment context
    result = ChatService().ask_stream(
        user_id=user_email,
        conversation_id=conversation_id,
        query=query,
        attached_file_path=attachment_path,
        attached_file_name=attachment_name,
    )

    def event_stream() -> str:
        logger.debug(
            "chat_stream_with_attachment started",
            extra={"conversation_id": result.get("conversation_id", ""), "attachment": attachment_path}
        )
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
        logger.debug(
            "chat_stream_with_attachment completed",
            extra={"conversation_id": result.get("conversation_id", ""), "citations_count": len(result.get("citations", []))}
        )

    return StreamingResponse(event_stream(), media_type="application/x-ndjson")
