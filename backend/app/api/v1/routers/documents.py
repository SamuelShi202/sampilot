import hashlib
import logging
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel

from app.core.security import get_current_user_email
from app.services.ingestion_service import IngestionService

router = APIRouter()
logger = logging.getLogger(__name__)


class DocumentItem(BaseModel):
    document_id: str
    filename: str
    status: str


DOCUMENTS: dict[str, DocumentItem] = {}
DOCUMENT_OWNERS: dict[str, str] = {}
DOCUMENT_HASHES: dict[str, str] = {}


@router.post("/upload", response_model=DocumentItem)
async def upload_document(file: UploadFile = File(...), user_email: str = Depends(get_current_user_email)) -> DocumentItem:
    logger.debug("upload_document called", extra={"user_email": user_email, "file_name": file.filename})
    content = await file.read()
    content_hash = hashlib.sha256(content).hexdigest()

    for doc_id, owner in DOCUMENT_OWNERS.items():
        if owner == user_email and DOCUMENT_HASHES.get(doc_id) == content_hash:
            logger.debug("Duplicate document rejected", extra={"user_email": user_email, "document_id": doc_id})
            raise HTTPException(status_code=409, detail="Duplicate document upload is not allowed")

    document_id = f"doc_{uuid4().hex[:8]}"
    IngestionService().index_document(document_id=document_id, filename=file.filename, data=content, owner_user_id=user_email)
    item = DocumentItem(document_id=document_id, filename=file.filename or "unknown", status="indexed")
    DOCUMENTS[document_id] = item
    DOCUMENT_OWNERS[document_id] = user_email
    DOCUMENT_HASHES[document_id] = content_hash
    logger.debug("Document indexed", extra={"user_email": user_email, "document_id": document_id, "file_name": file.filename})
    return item


@router.get("", response_model=list[DocumentItem])
def list_documents(user_email: str = Depends(get_current_user_email)) -> list[DocumentItem]:
    logger.debug("list_documents called", extra={"user_email": user_email})
    return [doc for doc_id, doc in DOCUMENTS.items() if DOCUMENT_OWNERS.get(doc_id) == user_email]


@router.get("/{document_id}", response_model=DocumentItem)
def get_document(document_id: str, user_email: str = Depends(get_current_user_email)) -> DocumentItem:
    logger.debug("get_document called", extra={"user_email": user_email, "document_id": document_id})
    if document_id not in DOCUMENTS or DOCUMENT_OWNERS.get(document_id) != user_email:
        raise HTTPException(status_code=404, detail="Document not found")
    return DOCUMENTS[document_id]


@router.delete("/{document_id}")
def delete_document(document_id: str, user_email: str = Depends(get_current_user_email)) -> dict[str, str]:
    logger.debug("delete_document called", extra={"user_email": user_email, "document_id": document_id})
    if document_id not in DOCUMENTS or DOCUMENT_OWNERS.get(document_id) != user_email:
        raise HTTPException(status_code=404, detail="Document not found")
    IngestionService().delete_document(document_id)
    DOCUMENTS.pop(document_id, None)
    DOCUMENT_OWNERS.pop(document_id, None)
    DOCUMENT_HASHES.pop(document_id, None)
    logger.debug("Document deleted", extra={"user_email": user_email, "document_id": document_id})
    return {"message": "deleted"}


@router.post("/{document_id}/reindex")
def reindex_document(document_id: str, user_email: str = Depends(get_current_user_email)) -> dict[str, str]:
    logger.debug("reindex_document called", extra={"user_email": user_email, "document_id": document_id})
    if document_id not in DOCUMENTS or DOCUMENT_OWNERS.get(document_id) != user_email:
        raise HTTPException(status_code=404, detail="Document not found")
    DOCUMENTS[document_id].status = "indexed"
    return {"message": "reindexed"}
