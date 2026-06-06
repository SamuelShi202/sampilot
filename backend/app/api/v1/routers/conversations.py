import logging

from fastapi import APIRouter, Depends, HTTPException

from app.core.security import get_current_user_email
from app.integrations.mongo_client import MongoClient

router = APIRouter()
logger = logging.getLogger(__name__)


@router.get("")
def list_conversations(user_email: str = Depends(get_current_user_email)) -> list[dict]:
    logger.debug("list_conversations called", extra={"user_email": user_email})
    return MongoClient().list_conversations(owner_user_id=user_email)


@router.get("/{conversation_id}")
def get_conversation(conversation_id: str, user_email: str = Depends(get_current_user_email)) -> dict:
    logger.debug("get_conversation called", extra={"user_email": user_email, "conversation_id": conversation_id})
    conversation = MongoClient().get_conversation(conversation_id=conversation_id, owner_user_id=user_email)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conversation


@router.delete("/{conversation_id}")
def delete_conversation(conversation_id: str, user_email: str = Depends(get_current_user_email)) -> dict[str, str]:
    logger.debug("delete_conversation called", extra={"user_email": user_email, "conversation_id": conversation_id})
    deleted = MongoClient().delete_conversation(conversation_id=conversation_id, owner_user_id=user_email)
    if not deleted:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {"message": "deleted"}
