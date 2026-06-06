import os
import logging
from typing import Any

try:
    import chromadb
except Exception:  # noqa: BLE001
    chromadb = None

from app.core.config import settings


class ChromaClient:
    _mem_store: dict[str, dict[str, Any]] = {}

    def __init__(self) -> None:
        self.logger = logging.getLogger(__name__)
        self._enabled = chromadb is not None
        if self._enabled:
            # Ensure in-cluster service names bypass corporate/system HTTP proxies.
            self._ensure_no_proxy_hosts([settings.chroma_host, "localhost", "127.0.0.1", "mongo", "redis"])
            client = chromadb.HttpClient(host=settings.chroma_host, port=settings.chroma_port)
            self.collection = client.get_or_create_collection(name=settings.chroma_collection)
            self.logger.debug("ChromaClient connected", extra={"host": settings.chroma_host, "port": settings.chroma_port, "collection": settings.chroma_collection})
        else:
            self.logger.debug("ChromaClient fallback memory mode enabled")

    @staticmethod
    def _ensure_no_proxy_hosts(hosts: list[str]) -> None:
        clean_hosts = [h.strip() for h in hosts if h and h.strip()]
        existing = os.environ.get("NO_PROXY") or os.environ.get("no_proxy") or ""
        existing_parts = [part.strip() for part in existing.split(",") if part.strip()]
        merged: list[str] = []
        for value in existing_parts + clean_hosts:
            if value not in merged:
                merged.append(value)
        merged_value = ",".join(merged)
        os.environ["NO_PROXY"] = merged_value
        os.environ["no_proxy"] = merged_value

    def upsert(self, chunk_id: str, text: str, metadata: dict[str, Any]) -> None:
        self.logger.debug("Chroma upsert called", extra={"chunk_id": chunk_id, "document_id": metadata.get("document_id", "")})
        if self._enabled:
            self.collection.upsert(ids=[chunk_id], documents=[text], metadatas=[metadata])
            return
        self._mem_store[chunk_id] = {"id": chunk_id, "text": text, "metadata": metadata}

    def query(self, query: str, top_k: int = 3) -> list[dict[str, Any]]:
        self.logger.debug("Chroma query called", extra={"query_len": len(query), "top_k": top_k})
        if self._enabled:
            result = self.collection.query(query_texts=[query], n_results=top_k)
            ids = result.get("ids", [[]])[0]
            docs = result.get("documents", [[]])[0]
            metas = result.get("metadatas", [[]])[0]

            return [
                {"id": ids[idx], "text": docs[idx], "metadata": metas[idx]}
                for idx in range(min(len(ids), len(docs), len(metas)))
            ]

        all_items = list(self._mem_store.values())
        return all_items[:top_k]

    def delete_by_document_id(self, document_id: str) -> None:
        self.logger.debug("Chroma delete_by_document_id called", extra={"document_id": document_id})
        if self._enabled:
            self.collection.delete(where={"document_id": document_id})
            return
        for key in [k for k, v in self._mem_store.items() if v.get("metadata", {}).get("document_id") == document_id]:
            self._mem_store.pop(key, None)
