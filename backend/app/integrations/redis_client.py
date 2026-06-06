import redis
import json
import logging
from datetime import UTC, datetime, timedelta

from app.core.config import settings


CONVERSATION_TTL_SECONDS = 24 * 60 * 60


class RedisClient:
    _local_sessions: dict[str, str] = {}
    _local_conversations: dict[tuple[str, str], dict] = {}
    _local_user_credentials: dict[str, str] = {}

    def __init__(self) -> None:
        self.logger = logging.getLogger(__name__)
        self._enabled = True
        try:
            self.client = redis.Redis(host=settings.redis_host, port=settings.redis_port, decode_responses=True)
            self.client.ping()
            self.logger.debug("RedisClient connected")
        except Exception:  # noqa: BLE001
            self._enabled = False
            self.logger.debug("RedisClient fallback mode enabled")

    @staticmethod
    def _conversation_meta_key(owner_user_id: str, conversation_id: str) -> str:
        return f"conversation:meta:{owner_user_id}:{conversation_id}"

    @staticmethod
    def _conversation_messages_key(owner_user_id: str, conversation_id: str) -> str:
        return f"conversation:messages:{owner_user_id}:{conversation_id}"

    @staticmethod
    def _conversation_index_key(owner_user_id: str) -> str:
        return f"conversation:index:{owner_user_id}"

    @staticmethod
    def _user_credentials_key(user_key: str) -> str:
        return f"user:credentials:{user_key}"

    def set_session(self, user_key: str, token: str) -> None:
        self.logger.debug("set_session called", extra={"user_key": user_key})
        if self._enabled:
            self.client.setex(f"session:{user_key}", settings.jwt_exp_minutes * 60, token)
            return
        self._local_sessions[user_key] = token

    def delete_session(self, user_key: str) -> None:
        self.logger.debug("delete_session called", extra={"user_key": user_key})
        if self._enabled:
            self.client.delete(f"session:{user_key}")
            return
        self._local_sessions.pop(user_key, None)

    def get_session(self, user_key: str) -> str | None:
        self.logger.debug("get_session called", extra={"user_key": user_key})
        if self._enabled:
            return self.client.get(f"session:{user_key}")
        return self._local_sessions.get(user_key)

    def set_user_credentials(self, user_key: str, password_hash: str) -> None:
        self.logger.debug("set_user_credentials called", extra={"user_key": user_key})
        if self._enabled:
            self.client.set(self._user_credentials_key(user_key), password_hash)
            return
        self._local_user_credentials[user_key] = password_hash

    def get_user_credentials(self, user_key: str) -> str | None:
        self.logger.debug("get_user_credentials called", extra={"user_key": user_key})
        if self._enabled:
            return self.client.get(self._user_credentials_key(user_key))
        return self._local_user_credentials.get(user_key)

    def cache_conversation_message(
        self,
        owner_user_id: str,
        conversation_id: str,
        role: str,
        content: str,
        citations: list[dict],
        title: str | None = None,
    ) -> None:
        self.logger.debug("cache_conversation_message called", extra={"owner_user_id": owner_user_id, "conversation_id": conversation_id, "role": role})
        now = datetime.now(UTC)
        now_iso = now.isoformat()
        now_score = now.timestamp()
        message = {
            "conversation_id": conversation_id,
            "owner_user_id": owner_user_id,
            "role": role,
            "content": content,
            "citations": citations,
            "created_at": now_iso,
        }

        if self._enabled:
            meta_key = self._conversation_meta_key(owner_user_id, conversation_id)
            messages_key = self._conversation_messages_key(owner_user_id, conversation_id)
            index_key = self._conversation_index_key(owner_user_id)
            resolved_title = title or "New Conversation"

            pipe = self.client.pipeline()
            pipe.hsetnx(meta_key, "conversation_id", conversation_id)
            pipe.hsetnx(meta_key, "owner_user_id", owner_user_id)
            pipe.hsetnx(meta_key, "created_at", now_iso)
            pipe.hsetnx(meta_key, "title", resolved_title)
            pipe.hset(meta_key, "updated_at", now_iso)
            pipe.expire(meta_key, CONVERSATION_TTL_SECONDS)
            pipe.rpush(messages_key, json.dumps(message))
            pipe.expire(messages_key, CONVERSATION_TTL_SECONDS)
            pipe.zadd(index_key, {conversation_id: now_score})
            pipe.expire(index_key, CONVERSATION_TTL_SECONDS)
            pipe.execute()
            return

        conv_key = (owner_user_id, conversation_id)
        existing = self._local_conversations.get(conv_key)
        if existing is None:
            existing = {
                "conversation_id": conversation_id,
                "owner_user_id": owner_user_id,
                "title": title or "New Conversation",
                "created_at": now_iso,
                "updated_at": now_iso,
                "messages": [],
                "expires_at": now + timedelta(seconds=CONVERSATION_TTL_SECONDS),
            }
            self._local_conversations[conv_key] = existing
        existing["updated_at"] = now_iso
        existing["expires_at"] = now + timedelta(seconds=CONVERSATION_TTL_SECONDS)
        existing["messages"].append(message)

    def get_recent_conversation(self, owner_user_id: str, conversation_id: str) -> dict | None:
        self.logger.debug("get_recent_conversation called", extra={"owner_user_id": owner_user_id, "conversation_id": conversation_id})
        if self._enabled:
            meta_key = self._conversation_meta_key(owner_user_id, conversation_id)
            messages_key = self._conversation_messages_key(owner_user_id, conversation_id)
            meta = self.client.hgetall(meta_key)
            if not meta:
                return None
            raw_messages = self.client.lrange(messages_key, 0, -1)
            messages = [json.loads(row) for row in raw_messages]
            return {
                "conversation_id": conversation_id,
                "title": meta.get("title", "New Conversation"),
                "created_at": meta.get("created_at"),
                "updated_at": meta.get("updated_at"),
                "messages": messages,
            }

        conv_key = (owner_user_id, conversation_id)
        conversation = self._local_conversations.get(conv_key)
        if conversation is None:
            return None
        if datetime.now(UTC) > conversation["expires_at"]:
            self._local_conversations.pop(conv_key, None)
            return None
        return {
            "conversation_id": conversation["conversation_id"],
            "title": conversation["title"],
            "created_at": conversation["created_at"],
            "updated_at": conversation["updated_at"],
            "messages": list(conversation["messages"]),
        }

    def list_recent_conversations(self, owner_user_id: str) -> list[dict]:
        self.logger.debug("list_recent_conversations called", extra={"owner_user_id": owner_user_id})
        if self._enabled:
            index_key = self._conversation_index_key(owner_user_id)
            conversation_ids = self.client.zrevrange(index_key, 0, -1)
            rows: list[dict] = []
            stale_ids: list[str] = []
            for conv_id in conversation_ids:
                meta = self.client.hgetall(self._conversation_meta_key(owner_user_id, conv_id))
                if not meta:
                    stale_ids.append(conv_id)
                    continue
                rows.append(
                    {
                        "conversation_id": conv_id,
                        "title": meta.get("title", "New Conversation"),
                        "created_at": meta.get("created_at"),
                        "updated_at": meta.get("updated_at"),
                    }
                )
            if stale_ids:
                self.client.zrem(index_key, *stale_ids)
            return rows

        now = datetime.now(UTC)
        rows: list[dict] = []
        expired_keys: list[tuple[str, str]] = []
        for (owner, conv_id), data in self._local_conversations.items():
            if owner != owner_user_id:
                continue
            if now > data["expires_at"]:
                expired_keys.append((owner, conv_id))
                continue
            rows.append(
                {
                    "conversation_id": conv_id,
                    "title": data["title"],
                    "created_at": data["created_at"],
                    "updated_at": data["updated_at"],
                }
            )
        for key in expired_keys:
            self._local_conversations.pop(key, None)
        rows.sort(key=lambda item: item.get("updated_at") or "", reverse=True)
        return rows

    def delete_recent_conversation(self, owner_user_id: str, conversation_id: str) -> None:
        self.logger.debug("delete_recent_conversation called", extra={"owner_user_id": owner_user_id, "conversation_id": conversation_id})
        if self._enabled:
            meta_key = self._conversation_meta_key(owner_user_id, conversation_id)
            messages_key = self._conversation_messages_key(owner_user_id, conversation_id)
            index_key = self._conversation_index_key(owner_user_id)
            pipe = self.client.pipeline()
            pipe.delete(meta_key)
            pipe.delete(messages_key)
            pipe.zrem(index_key, conversation_id)
            pipe.execute()
            return
        self._local_conversations.pop((owner_user_id, conversation_id), None)
