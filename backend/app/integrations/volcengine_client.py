import logging

from langchain_openai import ChatOpenAI

from app.core.config import settings


class VolcengineClient:
    def __init__(self) -> None:
        self.logger = logging.getLogger(__name__)

    @staticmethod
    def _build_llm(*, streaming: bool) -> ChatOpenAI:
        return ChatOpenAI(
            model=settings.volcengine_model,
            api_key=settings.volcengine_api_key,
            base_url=settings.volcengine_base_url,
            temperature=0.2,
            timeout=settings.volcengine_timeout_seconds,
            max_retries=max(settings.volcengine_max_retries, 0),
            streaming=streaming,
        )

    @staticmethod
    def _build_prompt(query: str, context: str, history: str = "") -> str:
        history_block = ""
        if history.strip():
            history_block = f"Conversation History:\n{history}\n\n"

        if context.strip():
            return (
                "You are SamPilot. Answer using only provided context. "
                "If context is insufficient, explicitly say so.\n\n"
                f"{history_block}"
                f"Context:\n{context}\n\nQuestion:\n{query}"
            )
        return (
            "You are SamPilot. No document context is available for this request. "
            "Answer the user question directly as a general assistant.\n\n"
            f"{history_block}"
            f"Question:\n{query}"
        )

    def generate_answer_stream(self, query: str, context: str, history: str = ""):
        """Yield response tokens one by one using streaming mode."""
        self.logger.debug("Volcengine generate_answer_stream called", extra={"query_len": len(query)})
        if not settings.volcengine_api_key:
            yield "Volcengine API key is not configured. This is a placeholder response."
            return

        prompt = self._build_prompt(query=query, context=context, history=history)
        try:
            llm = self._build_llm(streaming=True)
            for chunk in llm.stream(prompt):
                content = chunk.content
                if isinstance(content, str) and content:
                    yield content
                elif isinstance(content, list):
                    text = "".join(str(p) for p in content)
                    if text:
                        yield text
        except Exception as exc:  # noqa: BLE001
            self.logger.debug("Volcengine stream error", extra={"error": str(exc)})
            yield f"Volcengine request failed: {exc}"

    def generate_answer(self, query: str, context: str, history: str = "") -> str:
        self.logger.debug("Volcengine generate_answer called", extra={"query_len": len(query), "context_len": len(context), "history_len": len(history)})
        if not settings.volcengine_api_key:
            self.logger.debug("Volcengine API key missing")
            return "Volcengine API key is not configured. This is a placeholder response."

        prompt = self._build_prompt(query=query, context=context, history=history)
        try:
            llm = self._build_llm(streaming=False)
            response = llm.invoke(prompt)
            content = response.content
            self.logger.debug("Volcengine generate_answer success")
            if isinstance(content, str):
                return content
            if isinstance(content, list):
                return "".join(str(item) for item in content)
            return str(content)
        except Exception as exc:  # noqa: BLE001
            self.logger.debug("Volcengine unexpected error", extra={"error": str(exc)})
            return f"Volcengine request failed: {exc}"
