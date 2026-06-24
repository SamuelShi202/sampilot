import json
import logging
from langchain_core.tools import tool

logger = logging.getLogger(__name__)


from app.integrations.chroma_client import ChromaClient
from app.integrations.mongo_client import MongoClient
from app.integrations.volcengine_client import VolcengineClient


def _build_history_text(user_id: str, conversation_id: str, max_messages: int = 12) -> str:
    logger.debug("_build_history_text called", extra={"user_id": user_id, "conversation_id": conversation_id, "max_messages": max_messages})
    if not user_id or not conversation_id:
        return ""

    conversation = MongoClient().get_conversation(conversation_id=conversation_id, owner_user_id=user_id)
    if not conversation:
        return ""

    messages = conversation.get("messages", [])
    if not isinstance(messages, list):
        return ""

    lines: list[str] = []
    for message in messages[-max_messages:]:
        role = str(message.get("role", "")).strip().lower()
        content = str(message.get("content", "")).strip()
        if not content:
            continue
        if role == "user":
            lines.append(f"User: {content}")
        elif role == "assistant":
            lines.append(f"Assistant: {content}")
    return "\n".join(lines)

@tool("run_rag_query")
def run_rag_query(query: str, context_metadata: str = "") -> dict:
    """Run RAG query and return structured answer + citations.Run RAG query with provided question and optional context metadata.|Use RAG"""
    logger.debug("run_rag_query called", extra={"query_len": len(query), "has_context_metadata": bool(context_metadata.strip())})
    query_text = query.strip()
    if not query_text:
        return {"answer": "query must not be empty", "citations": []}

    metadata: dict = {}
    if context_metadata.strip():
        try:
            parsed = json.loads(context_metadata)
            if isinstance(parsed, dict):
                metadata = parsed
        except Exception:  # noqa: BLE001
            metadata = {}

    top_k = int(metadata.get("top_k", 3)) if str(metadata.get("top_k", "")).isdigit() else 3
    user_id = str(metadata.get("user_id", "")).strip()
    conversation_id = str(metadata.get("conversation_id", "")).strip()

    chunks = ChromaClient().query(query=query_text, top_k=top_k)
    logger.debug("RAG chunks fetched", extra={"top_k": top_k, "chunks_count": len(chunks)})
    context_text = "\n".join([item.get("text", "") for item in chunks]).strip()
    history_text = _build_history_text(user_id=user_id, conversation_id=conversation_id)

    answer = VolcengineClient().generate_answer(query=query_text, context=context_text, history=history_text)
    citations = [
        {
            "document_id": item.get("metadata", {}).get("document_id", "unknown"),
            "chunk_id": item.get("id", "unknown"),
            "source": item.get("metadata", {}).get("source_ref", "unknown"),
        }
        for item in chunks
    ]

    logger.debug("run_rag_query completed", extra={"citations_count": len(citations)})
    return {"answer": answer, "citations": citations}
