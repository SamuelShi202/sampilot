from io import BytesIO
import logging

from app.integrations.chroma_client import ChromaClient

try:
    from pypdf import PdfReader
except Exception:  # noqa: BLE001
    PdfReader = None


class IngestionService:
    _chunk_size = 1200
    _chunk_overlap = 150

    def __init__(self) -> None:
        self.logger = logging.getLogger(__name__)
        self.chroma = ChromaClient()

    def index_document(self, document_id: str, filename: str, data: bytes, owner_user_id: str = "demo-user") -> None:
        self.logger.debug("index_document called", extra={"document_id": document_id, "file_name": filename, "owner_user_id": owner_user_id})
        text = self._extract_text(filename=filename, data=data)
        chunks = self._chunk_text(text)
        self.logger.debug("Document chunked", extra={"document_id": document_id, "chunk_count": len(chunks)})

        for index, chunk in enumerate(chunks, start=1):
            chunk_id = f"{document_id}_chunk_{index}"
            self.chroma.upsert(
                chunk_id=chunk_id,
                text=chunk,
                metadata={
                    "document_id": document_id,
                    "source": filename,
                    "source_ref": filename,
                    "owner_user_id": owner_user_id,
                },
            )

    def _extract_text(self, filename: str, data: bytes) -> str:
        lower_name = (filename or "").lower()
        if lower_name.endswith(".pdf") and PdfReader is not None:
            try:
                reader = PdfReader(BytesIO(data))
                pages = [(page.extract_text() or "") for page in reader.pages]
                pdf_text = "\n".join(pages).strip()
                if pdf_text:
                    return self._normalize_text(pdf_text)
            except Exception:  # noqa: BLE001
                pass

        text = data.decode("utf-8", errors="ignore").strip()
        if text:
            return self._normalize_text(text)
        return f"Placeholder content for {filename}"

    @staticmethod
    def _normalize_text(text: str) -> str:
        return "\n".join(line.strip() for line in text.replace("\x00", "").splitlines() if line.strip())

    def _chunk_text(self, text: str) -> list[str]:
        if len(text) <= self._chunk_size:
            return [text]

        chunks: list[str] = []
        start = 0
        text_length = len(text)
        while start < text_length:
            end = min(start + self._chunk_size, text_length)
            chunk = text[start:end].strip()
            if chunk:
                chunks.append(chunk)
            if end >= text_length:
                break
            start = max(end - self._chunk_overlap, start + 1)

        return chunks or [text[: self._chunk_size]]

    def delete_document(self, document_id: str) -> None:
        self.logger.debug("delete_document called", extra={"document_id": document_id})
        self.chroma.delete_by_document_id(document_id)
