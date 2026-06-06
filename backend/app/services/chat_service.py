import logging
from uuid import uuid4
from collections.abc import Iterator

from app.integrations.mongo_client import MongoClient
from app.services.tool_agent_service import ToolAgentService


class ChatService:
    def __init__(self) -> None:
        self.logger = logging.getLogger(__name__)
        self.mongo = MongoClient()
        self.tool_agent = ToolAgentService()

    def ask(self, user_id: str, conversation_id: str | None, query: str) -> dict:
        self.logger.debug("ChatService.ask called", extra={"user_id": user_id, "conversation_id": conversation_id})
        conv_id = conversation_id or f"conv_{uuid4().hex[:8]}"
        result = self.tool_agent.try_handle(
            query=query,
            context_metadata={"user_id": user_id, "conversation_id": conv_id, "top_k": 3},
        )
        answer = result.get("answer", "")
        citations = result.get("citations", [])

        self.mongo.append_message(conv_id, user_id, "user", query, [])
        self.mongo.append_message(conv_id, user_id, "assistant", answer, citations)

        self.logger.debug("ChatService.ask completed", extra={"conversation_id": conv_id, "citations_count": len(citations)})

        return {
            "conversation_id": conv_id,
            "answer": answer,
            "citations": citations,
        }

    def ask_stream(self, user_id: str, conversation_id: str | None, query: str) -> dict:
        self.logger.debug("ChatService.ask_stream called", extra={"user_id": user_id, "conversation_id": conversation_id})
        conv_id = conversation_id or f"conv_{uuid4().hex[:8]}"
        result = self.tool_agent.try_handle_stream(
            query=query,
            context_metadata={"user_id": user_id, "conversation_id": conv_id, "top_k": 3},
        )
        citations = result.get("citations", [])
        stream = result.get("stream", [])

        self.mongo.append_message(conv_id, user_id, "user", query, [])

        def stream_iter() -> Iterator[str]:
            answer_parts: list[str] = []
            for chunk in stream:
                answer_parts.append(chunk)
                yield chunk
            answer = "".join(answer_parts)
            self.mongo.append_message(conv_id, user_id, "assistant", answer, citations)
            self.logger.debug("ChatService.ask_stream completed", extra={"conversation_id": conv_id, "citations_count": len(citations)})

        return {
            "conversation_id": conv_id,
            "citations": citations,
            "stream": stream_iter(),
        }
