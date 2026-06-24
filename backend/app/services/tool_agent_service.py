import asyncio
import json
import logging
import threading
from queue import Empty, Queue
from threading import Lock
from collections.abc import Iterator
from typing import Any

import httpx
from langchain.agents import AgentExecutor, create_tool_calling_agent
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_openai import ChatOpenAI

from app.core.config import settings
from app.integrations.volcengine_client import VolcengineClient
from app.integrations.mongo_client import MongoClient
from app.services.skills_registry import skills_registry
from app.services.mcp_tools_load_execute import get_cached_mcp_tools, load_mcp_tools

from app.tools.datetime_tool import get_current_gmt_time
from app.tools.weather_tool import get_weather_report
from app.tools.news_tool import get_latest_hot_news
from app.tools.rag_tool import run_rag_query
from app.services.skills_registry import load_skill

class ToolAgentService:
    def __init__(self) -> None:
        self.logger = logging.getLogger(__name__)
        self.fallback_llm = VolcengineClient()
        self.mongo = MongoClient()
        if not skills_registry.skills:
            skills_registry.load_skills()
        
        # Load MCP tools on initialization (cached after first load)
        self._mcp_tools = {}
        self._mcp_load_lock = Lock()
        self._load_mcp_tools_sync()

    def _load_mcp_tools_sync(self) -> None:
        """Load MCP tools synchronously by running the async loader in a new event loop."""
        with self._mcp_load_lock:
            try:
                cached_tools = get_cached_mcp_tools()
                if cached_tools:
                    self._mcp_tools = cached_tools
                    self.logger.debug("Using cached MCP tools", extra={"tool_count": len(self._mcp_tools)})
                    return

                # If we're already inside a running event loop, run MCP loading in a separate thread.
                try:
                    asyncio.get_running_loop()
                    result_holder: dict[str, Any] = {"tools": {}, "error": None}

                    def _loader_runner() -> None:
                        try:
                            result_holder["tools"] = asyncio.run(load_mcp_tools())
                        except Exception as exc:  # noqa: BLE001
                            result_holder["error"] = exc

                    runner = threading.Thread(target=_loader_runner, daemon=True)
                    runner.start()
                    runner.join(timeout=20)

                    if runner.is_alive():
                        self.logger.warning("MCP tool loading timed out")
                        self._mcp_tools = {}
                        return
                    if result_holder["error"] is not None:
                        raise result_holder["error"]

                    self._mcp_tools = result_holder["tools"] or {}
                    self.logger.debug("MCP tools loaded", extra={"tool_count": len(self._mcp_tools)})
                    return
                except RuntimeError:
                    # No running loop in this thread; safe to use asyncio.run directly.
                    self._mcp_tools = asyncio.run(load_mcp_tools())
                    self.logger.debug("MCP tools loaded", extra={"tool_count": len(self._mcp_tools)})
                    return
            except Exception as exc:  # noqa: BLE001
                self.logger.warning(f"Failed to load MCP tools: {exc}")
                self._mcp_tools = {}

    def try_handle(self, query: str, context_metadata: dict | None = None) -> dict:
        self.logger.debug("ToolAgentService.try_handle called")
        if not query.strip():
            self.logger.debug("ToolAgentService.try_handle empty query")
            return {"answer": "query must not be empty", "citations": [], "tool_name": "none"}

        metadata = context_metadata or {}
        history_text = self._build_chat_history_text(metadata)

        try:
            executor = self._get_agent_executor(context_metadata=metadata)
            result = executor.invoke({"input": query, "chat_history": history_text})
        except Exception as exc:  # noqa: BLE001
            self.logger.debug("LangChain agent invocation failed", extra={"error": str(exc)})
            strMsg = f"LangChain agent invocation failed, Tool agent failed: {exc}"
            # Fallback keeps service available when tool-calling transport is temporarily unavailable.
            # fallback_answer = self.fallback_llm.generate_answer(query=query, context="", history=history_text)
            return {"answer": strMsg, "citations": [], "tool_name": "none"}

        output_text = str(result.get("output", ""))
        intermediate_steps = result.get("intermediate_steps", [])
        tool_name = "none"
        citations: list[dict] = []

        if intermediate_steps:
            last_action, last_observation = intermediate_steps[-1]
            tool_name = str(getattr(last_action, "tool", "none") or "none")
            parsed_observation = self._try_parse_dict(last_observation)
            if tool_name == "rag_query" and isinstance(parsed_observation, dict):
                output_text = str(parsed_observation.get("answer", output_text))
                raw_citations = parsed_observation.get("citations", [])
                citations = raw_citations if isinstance(raw_citations, list) else []

        self.logger.debug("LangChain agent completed", extra={"tool_name": tool_name, "citations_count": len(citations)})
        return {"answer": output_text, "citations": citations, "tool_name": tool_name}

    def try_handle_stream(self, query: str, context_metadata: dict | None = None) -> dict:
        self.logger.debug("ToolAgentService.try_handle_stream called")
        if not query.strip():
            return {
                "stream": iter(["query must not be empty"]),
                "citations": [],
                "tool_name": "none",
            }

        metadata = context_metadata or {}
        history_text = self._build_chat_history_text(metadata)
        token_queue: Queue[str] = Queue()
        done_event = threading.Event()
        citations_holder: list[dict] = []
        tool_name_holder = {"value": "none"}
        stream_meta = {"saw_token": False}

        class _StreamingTokenHandler(BaseCallbackHandler):
            def on_llm_new_token(self, token: str, **kwargs: Any) -> None:  # noqa: ARG002
                if not token:
                    return
                stream_meta["saw_token"] = True
                token_queue.put(token)

        handler = _StreamingTokenHandler()

        def worker() -> None:
            try:
                executor = self._get_agent_executor(
                    context_metadata=metadata,
                    streaming=True,
                    callbacks=[handler],
                )
                result = executor.invoke({"input": query, "chat_history": history_text})
                output_text = str(result.get("output", ""))
                intermediate_steps = result.get("intermediate_steps", [])
                if intermediate_steps:
                    last_action, last_observation = intermediate_steps[-1]
                    tool_name_holder["value"] = str(getattr(last_action, "tool", "none") or "none")
                    parsed_observation = self._try_parse_dict(last_observation)
                    if tool_name_holder["value"] == "rag_query" and isinstance(parsed_observation, dict):
                        output_text = str(parsed_observation.get("answer", output_text))
                        raw_citations = parsed_observation.get("citations", [])
                        if isinstance(raw_citations, list):
                            citations_holder.clear()
                            citations_holder.extend(raw_citations)

                # If provider/tool path didn't emit token callbacks, stream by chunks at completion.
                if not stream_meta["saw_token"] and output_text:
                    chunk_size = 48
                    for i in range(0, len(output_text), chunk_size):
                        token_queue.put(output_text[i : i + chunk_size])

            except Exception as exc:  # noqa: BLE001
                self.logger.debug("LangChain streaming invocation failed", extra={"error": str(exc)})
                try:
                    for token in self.fallback_llm.generate_answer_stream(
                        query=query,
                        context="",
                        history=history_text,
                    ):
                        token_queue.put(token)
                except Exception as fallback_exc:  # noqa: BLE001
                    token_queue.put(f"Tool agent failed: {fallback_exc}")
            finally:
                done_event.set()

        threading.Thread(target=worker, daemon=True).start()

        def stream_iter() -> Iterator[str]:
            while not done_event.is_set() or not token_queue.empty():
                try:
                    yield token_queue.get(timeout=0.2)
                except Empty:
                    continue

        return {
            "stream": stream_iter(),
            "citations": citations_holder,
            "tool_name": tool_name_holder["value"],
        }

    def _get_agent_executor(
        self,
        context_metadata: dict[str, Any],
        *,
        streaming: bool = False,
        callbacks: list[BaseCallbackHandler] | None = None,
    ) -> AgentExecutor:
        if not settings.volcengine_api_key:
            raise RuntimeError("VOLCENGINE_API_KEY is required for LangChain tool agent")

        transport = httpx.HTTPTransport(retries=max(settings.volcengine_max_retries, 0))
        http_client = httpx.Client(
            timeout=settings.volcengine_timeout_seconds,
            transport=transport,
            trust_env=False,
            http2=False,
            headers={"Connection": "close"},
        )

        llm = ChatOpenAI(
            model=settings.volcengine_model,
            api_key=settings.volcengine_api_key,
            base_url=settings.volcengine_base_url,
            temperature=0.1,
            timeout=settings.volcengine_timeout_seconds,
            max_retries=max(settings.volcengine_max_retries, 0),
            http_client=http_client,
            streaming=streaming,
            callbacks=callbacks,
        )

        tools = self._build_langchain_tools(context_metadata=context_metadata)

        skills_overview = self._build_skills_overview_text()
        self.logger.debug(
            "Prepared skills overview for agent prompt",
            extra={"skills_count": len(skills_registry.skill_bindings)},
        )

        prompt_partial_values: dict[str, str] = {
            "skills_overview": skills_overview,
        }

        # Build prompt messages dynamically, including attachment context if present
        prompt_messages = [
            (
                "system",
                "You are SamPilot, you are a chatbot. "
                "If skills is required, please call load_skill tool function to load the full skill. "
                "The full skills list are as follows:\n{skills_overview}\n"
                "Use tools when strictly relevant, strictly prohibit using the last tool as the default tool."
                " If the user query is not relevant to any tool, answer directly without using any tool."
                "After tools are called, please also check skills to see if any skills can be used to format the output."
            ),
            (
                "system",
                "Conversation History:\n{chat_history}",
            ),
        ]
        
        # Add attachment context if file is attached
        attached_file_path = str(context_metadata.get("attached_file_path", "")).strip()
        attached_file_name = str(context_metadata.get("attached_file_name", "")).strip()
        if attached_file_path:
            attachment_context = f"Attached Document:\nFile: {attached_file_name}\nPath: {attached_file_path}\n\nWhen tools can process files, use the provided file path above. Do not attempt to invent or modify file paths."
            prompt_messages.append(("system", "{attachment_context}"))
            prompt_partial_values["attachment_context"] = attachment_context
        
        prompt_messages.extend([
            ("human", "{input}"),
            MessagesPlaceholder(variable_name="agent_scratchpad"),
        ])

        prompt = ChatPromptTemplate.from_messages(prompt_messages).partial(**prompt_partial_values)

        agent = create_tool_calling_agent(llm=llm, tools=tools, prompt=prompt)
        return AgentExecutor(agent=agent, tools=tools, return_intermediate_steps=True, verbose=False)

    def _build_skills_overview_text(self) -> str:
        skill_rows = skills_registry.llm_router_skills()
        if not skill_rows:
            return "No skills available."

        lines: list[str] = []
        for index, row in enumerate(skill_rows, start=1):
            name = str(row.get("name", "")).strip()
            description = str(row.get("description", "")).strip()
            if not name:
                continue

            if description:
                lines.append(f"{index}. {name}: {description}")
            else:
                lines.append(f"{index}. {name}")

        return "\n".join(lines) if lines else "No skills available."

    def _build_langchain_tools(self, context_metadata: dict[str, Any]) -> list:
        # Ensure MCP tools are available even if initial startup loading failed transiently.
        if not self._mcp_tools:
            self._load_mcp_tools_sync()

        tools: list = []
        tools.append(get_current_gmt_time)
        tools.append(get_weather_report)
        tools.append(get_latest_hot_news)
        tools.append(run_rag_query)
        tools.append(load_skill)
        
        # Add MCP tools if available
        if self._mcp_tools:
            tools.extend(self._mcp_tools.values())
            self.logger.debug(f"Added {len(self._mcp_tools)} MCP tools to agent")
        
        return tools

    def _build_chat_history_text(self, context_metadata: dict[str, Any], max_messages: int = 12) -> str:
        user_id = str(context_metadata.get("user_id", "")).strip()
        conversation_id = str(context_metadata.get("conversation_id", "")).strip()
        if not user_id or not conversation_id:
            return ""

        conversation = self.mongo.get_conversation(conversation_id=conversation_id, owner_user_id=user_id)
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

    @staticmethod
    def _try_parse_dict(value: Any) -> dict | None:
        if isinstance(value, dict):
            return value
        text = str(value or "").strip()
        if not text:
            return None
        try:
            parsed = json.loads(text)
            if isinstance(parsed, dict):
                return parsed
        except Exception:  # noqa: BLE001
            return None
        return None
