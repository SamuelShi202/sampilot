from collections import defaultdict
import logging
from datetime import UTC, datetime

from pymongo import MongoClient as PyMongoClient

from app.core.config import settings
from app.integrations.redis_client import RedisClient


def _build_conversation_title(content: str) -> str:
    title = " ".join(content.strip().split())
    if not title:
        return "New Conversation"
    return title[:20]


class MongoClient:
    _fallback_store: dict[str, list[dict]] = defaultdict(list)
    _fallback_owner: dict[str, str] = {}

    def __init__(self) -> None:
        self.logger = logging.getLogger(__name__)
        self._enabled = True
        self.redis = RedisClient()
        try:
            self.client = PyMongoClient(settings.mongodb_uri, serverSelectionTimeoutMS=1000)
            self.db = self.client[settings.mongodb_db]
            self.client.admin.command("ping")
            self.logger.debug("MongoClient connected")
        except Exception:  # noqa: BLE001
            self._enabled = False
            self.logger.debug("MongoClient fallback mode enabled")

    def append_message(
        self,
        conversation_id: str,
        owner_user_id: str,
        role: str,
        content: str,
        citations: list[dict],
    ) -> None:
        self.logger.debug("append_message called", extra={"conversation_id": conversation_id, "owner_user_id": owner_user_id, "role": role})
        now_iso = datetime.now(UTC).isoformat()
        title = _build_conversation_title(content) if role == "user" else None
        message = {
            "conversation_id": conversation_id,
            "owner_user_id": owner_user_id,
            "role": role,
            "content": content,
            "citations": citations,
            "created_at": now_iso,
        }
        if self._enabled:
            self.db.messages.insert_one(message)
            self.db.conversations.update_one(
                {"conversation_id": conversation_id},
                {
                    "$setOnInsert": {
                        "conversation_id": conversation_id,
                        "owner_user_id": owner_user_id,
                        "title": title or "New Conversation",
                        "created_at": now_iso,
                    },
                    "$set": {"updated_at": now_iso},
                },
                upsert=True,
            )

        else:
            self._fallback_owner[conversation_id] = owner_user_id
            self._fallback_store[conversation_id].append(message)

        self.redis.cache_conversation_message(
            owner_user_id=owner_user_id,
            conversation_id=conversation_id,
            role=role,
            content=content,
            citations=citations,
            title=title,
        )

    def list_conversations(self, owner_user_id: str) -> list[dict]:
        self.logger.debug("list_conversations called", extra={"owner_user_id": owner_user_id})
        recent_rows = self.redis.list_recent_conversations(owner_user_id=owner_user_id)
        recent_by_id = {row.get("conversation_id"): row for row in recent_rows if row.get("conversation_id")}

        if self._enabled:
            mongo_rows = list(
                self.db.conversations.find({"owner_user_id": owner_user_id}, {"_id": 0}).sort("updated_at", -1)
            )
        else:
            mongo_rows = [
                {"conversation_id": key, "title": "New Conversation"}
                for key, value in self._fallback_owner.items()
                if value == owner_user_id
            ]

        older_rows: list[dict] = []
        for row in mongo_rows:
            conv_id = row.get("conversation_id")
            if not conv_id or conv_id in recent_by_id:
                continue
            older_rows.append(row)

        older_rows.sort(key=lambda item: item.get("updated_at") or "", reverse=True)
        return recent_rows + older_rows

    def get_conversation(self, conversation_id: str, owner_user_id: str) -> dict | None:
        self.logger.debug("get_conversation called", extra={"conversation_id": conversation_id, "owner_user_id": owner_user_id})
        recent = self.redis.get_recent_conversation(owner_user_id=owner_user_id, conversation_id=conversation_id)
        if recent is not None:
            return {"conversation_id": conversation_id, "messages": recent.get("messages", [])}

        if self._enabled:
            exists = self.db.conversations.find_one(
                {"conversation_id": conversation_id, "owner_user_id": owner_user_id},
                {"_id": 0, "conversation_id": 1},
            )
            if not exists:
                return None
            messages = list(
                self.db.messages.find(
                    {"conversation_id": conversation_id, "owner_user_id": owner_user_id}, {"_id": 0}
                ).sort("created_at", 1)
            )
            return {"conversation_id": conversation_id, "messages": messages}
        if self._fallback_owner.get(conversation_id) != owner_user_id:
            return None
        return {"conversation_id": conversation_id, "messages": self._fallback_store.get(conversation_id, [])}

    def delete_conversation(self, conversation_id: str, owner_user_id: str) -> bool:
        self.logger.debug("delete_conversation called", extra={"conversation_id": conversation_id, "owner_user_id": owner_user_id})
        self.redis.delete_recent_conversation(owner_user_id=owner_user_id, conversation_id=conversation_id)

        if self._enabled:
            deleted = self.db.conversations.delete_one(
                {"conversation_id": conversation_id, "owner_user_id": owner_user_id}
            )
            if deleted.deleted_count == 0:
                return False
            self.db.messages.delete_many({"conversation_id": conversation_id, "owner_user_id": owner_user_id})
            return True

        if self._fallback_owner.get(conversation_id) != owner_user_id:
            return False
        self._fallback_store.pop(conversation_id, None)
        self._fallback_owner.pop(conversation_id, None)
        return True
