# DocPilot v1 Design Document

## 1. Document Information
- Version: v1.0
- Status: Draft for implementation
- Date: 2026-06-04
- Scope: DocPilot v1
- Audience: Product, frontend engineers, backend engineers, DevOps, QA

## 2. Executive Summary
DocPilot v1 is a customer-facing web chatbot for document-grounded Q&A (RAG). The system is split into:
- Frontend: React application served by NGINX in a dedicated container image.
- Backend: Python FastAPI REST API in a dedicated container image.

Core technical stack and constraints:
- LLM provider: DeepSeek
- RAG framework: LangChain
- Vector store: Chroma
- Session store: Redis
- Persistent chat history store: MongoDB
- External access: HTTPS-only
- Retrieval mode: semantic-only for v1
- Chat response mode: streaming for v1
- Authentication: JWT email/password

## 3. Background and Problem Statement
Teams need reliable answers from internal document collections, but raw LLM calls can produce hallucinations and do not provide traceability. DocPilot addresses this by combining semantic retrieval over indexed documents with answer generation constrained by retrieved context and citations.

## 4. Goals and Non-Goals
### 4.1 Goals
- Deliver a production-ready MVP for document-grounded chat.
- Provide citation-backed answers for trust and traceability.
- Support document upload, indexing, querying, and deletion.
- Persist conversation history across sessions.
- Deploy frontend and backend independently with HTTPS-only public access.
- Standardize visual branding with a primary UI color token set to #005AFF.

### 4.2 Non-Goals
- No multimodal inputs (audio/image/video) in v1.
- No hybrid retrieval or reranking in v1.
- No enterprise compliance certification package in v1.

## 5. User Roles and Primary User Journeys
### 5.1 Roles
- End User: uploads documents, asks questions, views history.
- System Admin (operational): monitors health, logs, and deployments.

### 5.2 Primary Journeys
- J0: User opens login page, registers a new account, and then logs in.
- J1: User registers/logs in and starts a chat.
- J2: User uploads a document and waits for indexing completion.
- J3: User asks a question and receives an answer with citations.
- J4: User revisits past conversations after refresh/re-login.
- J5: User deletes a document and content is removed from retrieval scope.

## 6. Functional Requirements
### 6.1 Authentication and Session
- FR-1: User registration with email/password.
- FR-2: User login issues JWT access token and refresh token.
- FR-3: Refresh endpoint rotates tokens per policy.
- FR-4: Logout invalidates active session/token via Redis state.
- FR-5: Protected endpoints require valid JWT and active session state.
- FR-5.1: Frontend must provide a user-facing registration flow on the auth page (not login-only).
- FR-5.2: Registration success should allow immediate authenticated access (auto-login or direct login path).

### 6.2 Document Management
- FR-6: Upload supported file types: PDF, DOCX, TXT, MD.
- FR-7: Persist document metadata and indexing status.
- FR-8: List user-owned documents with statuses.
- FR-9: Delete user-owned document and linked vectors.
- FR-10: Re-index endpoint for document refresh.
- FR-10.1: Main left sidebar must place `Documents Management` as the first functional menu item.
- FR-10.2: Clicking `Documents Management` opens a dedicated document management page.
- FR-10.3: The document management page must show documents in a table view.
- FR-10.4: Table view must support add/upload and delete actions.
- FR-10.5: Delete action means removing the document from Chroma (vector data) and from document metadata listing.
- FR-10.6: Upload action means ingesting and writing document embeddings to Chroma.
- FR-10.7: Duplicate upload prevention is required for the same user scope; the same document must not be uploaded twice.
- FR-10.8: Duplicate detection should be based on deterministic checks (for example file hash/content hash plus owner scope), not filename only.

### 6.3 Ingestion and Indexing
- FR-11: Parse uploaded documents into plain text.
- FR-12: Chunk text via LangChain chunking policy.
- FR-13: Generate embeddings and write to Chroma.
- FR-14: Store chunk metadata required for citations.
- FR-15: Mark indexing lifecycle states: uploaded, processing, indexed, failed.

### 6.4 Chat and Retrieval
- FR-16: Query endpoint accepts conversation_id (optional) and user query.
- FR-17: Perform semantic retrieval top-k against Chroma.
- FR-18: Compose prompt with retrieved context and policy instructions.
- FR-19: Generate answer from DeepSeek and return structured response.
- FR-20: Persist user and assistant messages to MongoDB.
- FR-20.1: Chat responses must be streamed to the frontend in incremental chunks.
- FR-20.2: Frontend chat experience must follow a ChatGPT-like single-thread interaction box.
- FR-20.3: Frontend must not display citations in the chat UI.
- FR-20.4: Frontend must not display conversation history/messages list in the UI.
- FR-20.5: Before the first streamed token arrives, frontend must display a `Thinking......` placeholder in the assistant output area.
- FR-20.6: Chat output container must be scrollable, and during streaming it must auto-scroll to keep the latest output visible.

### 6.5 Citation and Fallback
- FR-21: Answer response includes citations for grounded claims.
- FR-22: If no document is uploaded or no retrievable context exists, the backend must directly send the user query to the LLM and return the LLM response.
- FR-23: Never fabricate source references.

### 6.6 History and Conversations
- FR-24: Persist conversations/messages in MongoDB.
- FR-25: List conversation summaries.
- FR-26: Retrieve full conversation by id.
- FR-27: Enforce user-level data isolation for all history endpoints.

### 6.7 Agent Tools (LangChain)
- FR-28: Backend must provide a dedicated `tools` folder to hold tool implementations.
- FR-29: LangChain AI agent must be able to invoke registered tools based on user intent.
- FR-30: Implement a current time/date tool that returns GMT time with exact format `GMT:YYYY-MM-DD HH:mm:ss`.
- FR-30.1: When user asks current time or current date, the current time/date tool must be invoked.
- FR-31: Implement a weather tool that takes city name as input and returns weather, suggested clothes, and suggested way to go out.
- FR-31.1: When user asks weather, the weather tool must be invoked.
- FR-32: Implement a hot news tool that returns latest 5 hot news items.
- FR-32.1: Each news item must include source link and short description.
- FR-32.2: Hot news source must be `https://www.chinadaily.com.cn/world`.
- FR-33: RAG query capability must be implemented as a callable tool that can be invoked by the LangChain agent.
- FR-33.1: RAG tool input must include user query and optional conversation context metadata.
- FR-33.2: RAG tool output must include generated answer and retrieval citations in structured form for backend use.
- FR-34: All tools must be modeled as skills and registered in a unified skills registry.
- FR-34.1: LangChain must load all registered skills during service startup.
- FR-34.2: Skill loading failures must be logged and surfaced in readiness diagnostics.
- FR-34.3: Skill registration must support future extension without changing core chat orchestration.

## 7. Non-Functional Requirements
### 7.1 Performance
- NFR-1: p95 chat endpoint latency <= 4.0s under baseline load.
- NFR-2: p95 retrieval stage latency <= 800ms.
- NFR-3: Typical upload-to-index <= 60s for small files.

### 7.2 Availability and Reliability
- NFR-4: Monthly availability target 99.5% for public APIs.
- NFR-5: Failed indexing supports bounded retry policy.
- NFR-6: Re-index and delete operations are idempotent or safely repeatable.

### 7.3 Scale and Cost
- NFR-7: Launch scale target <10k documents total.
- NFR-8: Baseline support for >=100 concurrent active sessions.
- NFR-9: Configurable top-k and token budgets to control cost.

## 8. Architecture Overview
```mermaid
flowchart LR
  U[User Browser] -->|HTTPS| FE[React Frontend via NGINX]
  FE -->|REST HTTPS| BE[FastAPI Backend]
  BE --> LC[LangChain]
  LC --> DS[DeepSeek API]
  LC --> CH[Chroma]
  BE --> MO[MongoDB]
  BE --> RE[Redis]
```

## 9. Component Design
### 9.1 Frontend (React)
Responsibilities:
- Authentication UI and token-aware API usage.
- Chat interface with streaming response rendering.
- Document upload/list/delete/re-index controls.
- Chat interaction only (no conversation history navigation UI).

Implemented UI behaviors (latest):
- Login page is shown before entering the main chat page.
- Default login values are prefilled for demo use: john.deo@qq.com / johndeo2026!.
- Main page includes a top horizontal bar showing logged-in user identity.
- Top bar actions include Logout and About.
- About opens a dialog showing frontend version: 0.1.0.
- Primary action buttons have hover-state color feedback (darker than #005AFF).
- Frontend product branding text is SamPilot.

Navigation and page behavior requirements:
- Left sidebar `Documents Management` must be the first functional menu item.
- `Documents Management` opens a dedicated page (not only inline controls in chat view).
- The page must display a document list table and support upload/delete actions.
- Duplicate uploads must be prevented and surfaced with clear user feedback.

Chat UI behavior requirements:
- Chat input/output area must be ChatGPT-like with streaming answer rendering.
- Citations are generated backend-side but are not shown in the chat UI.
- Conversation history can be persisted backend-side but must not be shown as message list/navigation in the frontend UI.
- If no streamed text has arrived yet, show `Thinking......` in the assistant message bubble.
- Output panel must show a scrollbar and automatically move to the bottom as new streamed chunks are appended.
- New session control is displayed above the output panel as a pen-icon button; on hover it displays `New Session`.

UI design token baseline:
- Primary brand color: #005AFF.
- All primary action components (buttons, links, focus accents, active states) should use the primary brand color token unless accessibility constraints require contrast adjustments.
- Hover token for interactive buttons: #0046C7.

Initial module map:
- app/pages/features/components/services/hooks/store/types/utils

### 9.2 Backend (FastAPI)
Responsibilities:
- Authn/authz and session checks.
- File intake, indexing orchestration, retrieval, prompting, response formatting.
- Persistence to MongoDB and session state interaction with Redis.

Router groups:
- auth
- documents
- chat
- conversations
- health

Service groups:
- auth
- sessions
- ingestion
- retrieval
- chat
- tools

Integrations:
- deepseek
- chroma
- mongo
- redis

Agent tooling:
- Tool implementation folder: `backend/app/tools/`
- Tool registry and binding to LangChain agent/tool-calling flow
- RAG query is exposed as an agent-callable tool skill
- Skills registry is initialized during backend startup and loaded into LangChain runtime context

RAG modules:
- chunking
- prompts
- chains

## 10. Data Design
### 10.1 MongoDB Collections
conversations:
- conversation_id
- owner_user_id
- title
- created_at
- updated_at

messages:
- message_id
- conversation_id
- role (user|assistant|system)
- content
- citations
- model_name
- token_usage
- latency_ms
- created_at

### 10.2 Redis Keys
session:{session_id}:
- user_id
- token_jti
- issued_at
- expires_at
- status (active|revoked)

optional rate-limit counters:
- ratelimit:user:{user_id}:{window}
- ratelimit:ip:{ip}:{window}

### 10.3 Chroma Schema
collection: docpilot_chunks
- id: chunk_id
- embedding: vector
- metadata:
  - owner_user_id
  - document_id
  - source_ref
  - page_or_section
  - content_hash
  - indexed_at

## 11. API Design
### 11.1 Endpoints
Auth:
- POST /api/v1/auth/register
- POST /api/v1/auth/login
- POST /api/v1/auth/refresh
- POST /api/v1/auth/logout

Documents:
- POST /api/v1/documents/upload
- GET /api/v1/documents
- GET /api/v1/documents/{document_id}
- DELETE /api/v1/documents/{document_id}
- POST /api/v1/documents/{document_id}/reindex

Chat/Conversations:
- POST /api/v1/chat/query
- GET /api/v1/chat/stream
- GET /api/v1/conversations
- GET /api/v1/conversations/{conversation_id}
- DELETE /api/v1/conversations/{conversation_id}

System:
- GET /api/v1/health/live
- GET /api/v1/health/ready

### 11.2 Chat API Contract
Request:
```json
{
  "conversation_id": "optional-conv-id",
  "query": "Summarize the key conclusions of this policy document"
}
```

Response:
```json
{
  "request_id": "req_123",
  "conversation_id": "conv_123",
  "answer": "...",
  "citations": [
    {
      "document_id": "doc_1",
      "chunk_id": "chunk_9",
      "source": "policy.pdf#p3"
    }
  ],
  "usage": {
    "prompt_tokens": 800,
    "completion_tokens": 180,
    "total_tokens": 980
  },
  "created_at": "2026-06-04T10:00:00Z"
}
```

Error model:
```json
{
  "request_id": "req_123",
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "query must not be empty",
    "details": {}
  }
}
```

## 12. Core Sequence Flows
### 12.1 Upload and Indexing
```mermaid
sequenceDiagram
  participant C as Client
  participant API as FastAPI
  participant ING as Ingestion Service
  participant CH as Chroma
  participant MO as MongoDB
  C->>API: Upload file
  API->>MO: Create document(status=uploaded)
  API->>ING: Parse and chunk
  ING->>CH: Upsert vectors + metadata
  ING->>MO: Update document(status=indexed)
  API-->>C: Upload/Index result
```

### 12.2 Query and Persist History
```mermaid
sequenceDiagram
  participant C as Client
  participant API as FastAPI
  participant RET as Retrieval Service
  participant DS as DeepSeek
  participant MO as MongoDB
  C->>API: POST /chat/query
  API->>RET: semantic retrieve(top-k)
  RET-->>API: context chunks
  API->>DS: prompt(context + query)
  DS-->>API: answer
  API->>MO: save user message
  API->>MO: save assistant message + citations
  API-->>C: answer + citations
```

## 13. Security Design
- HTTPS-only public exposure with TLS termination at ingress/proxy.
- JWT auth + Redis-backed session revocation checks.
- User-level authorization on documents and conversations.
- CORS allowlist for frontend domains.
- Upload validation: file type and size limits.
- Rate limiting by user and IP.
- DeepSeek API key and secrets managed server-side only.
- Security event logging for auth and sensitive actions.

## 14. Observability and Operations
### 14.1 Logging
- Structured JSON logs with request_id and user_id (when available).
- Key events: auth actions, upload/index states, chat request outcomes.

### 14.2 Metrics
- API request count and latency by endpoint.
- 4xx/5xx rates.
- Retrieval latency and top-k usage.
- Indexing success/failure counts.
- DeepSeek token usage.

### 14.3 Alerting
- Sustained 5xx above threshold.
- Dependency connectivity failures (MongoDB/Redis/Chroma/DeepSeek).
- Indexing failure spikes.

### 14.4 Health
- /health/live for process liveness.
- /health/ready for dependency readiness checks.

## 15. Deployment Design
### 15.1 Container Images
- Frontend image: build React static files, serve via NGINX.
- Backend image: FastAPI app with production ASGI server.

### 15.2 Environment Configuration
Required backend env groups:
- DEEPSEEK_* (api endpoint/key/model)
- CHROMA_* (host/port/collection)
- MONGODB_* (uri/db)
- REDIS_* (host/port/auth)
- JWT_* (secret, ttl)
- APP_* (cors allowlist, limits, logging)

### 15.3 Runtime Topology
- Public: HTTPS endpoint to frontend and/or API gateway.
- Private service network for backend dependencies.
- Frontend and backend versioned and deployed independently.

## 16. Testing Strategy
### 16.1 Unit Tests
- Chunking policy behavior
- Retrieval filters and top-k bounds
- Prompt assembly rules
- Auth/session logic

### 16.2 Integration Tests
- FastAPI with MongoDB, Redis, and Chroma interactions
- Upload->index->query workflow
- Access control isolation between users

### 16.3 End-to-End Tests
- Register/login -> upload doc -> ask question -> verify citation
- Refresh/re-login -> fetch history
- Delete doc -> verify content no longer retrieved

## 17. Acceptance Criteria
- AC-1: Auth flow works (register/login/refresh/logout).
- AC-2: User can upload and index supported documents.
- AC-3: Query returns grounded answer with citations.
- AC-4: When no document context exists, query is forwarded directly to the LLM and the response is returned without retrieval citations.
- AC-5: Conversation history persists across sessions.
- AC-6: Cross-user access is blocked.
- AC-7: Plain HTTP access is denied or redirected; HTTPS enforced.
- AC-8: Frontend and backend images build and run independently.
- AC-9: Authenticated main page shows top horizontal bar with logged-in user, Logout, and About actions.
- AC-10: About dialog shows current frontend version.
- AC-11: Primary buttons change color on mouse hover.
- AC-12: Auth page supports new user self-registration.
- AC-13: Left sidebar shows `Documents Management` first and opens its dedicated page.
- AC-14: Documents page renders a table list with upload and delete actions.
- AC-15: Deleting a document removes it from Chroma-backed retrieval scope and listing.
- AC-16: Re-uploading the same document for the same user is blocked as duplicate.
- AC-17: Chat responses are streamed token-by-token or chunk-by-chunk to the frontend.
- AC-18: Chat UI does not display citations.
- AC-19: Chat UI does not display conversation message history/navigation.
- AC-20: While waiting for first streamed content, `Thinking......` is visible in the assistant output bubble.
- AC-21: Chat output panel auto-scrolls to the newest streamed content.

## 18. Risks and Mitigations
- Risk: low retrieval quality on heterogeneous docs.
  - Mitigation: tune chunk size/overlap/top-k and improve preprocessing.
- Risk: latency spikes from large context prompts.
  - Mitigation: token budget controls and retrieval bounds.
- Risk: indexing failures for malformed files.
  - Mitigation: validation, retries, clear failure states.

## 19. Milestones
- M1: Project bootstrap, health endpoints, CI baseline.
- M2: Auth + Redis session lifecycle.
- M3: Upload/index pipeline with Chroma.
- M4: Chat query with DeepSeek + citations.
- M5: MongoDB history APIs and frontend history UI.
- M6: Security hardening, load test, release readiness.

## 20. Open Decisions (if any)
- Define exact file size limits for upload in v1.
- Define exact top-k default and max token budgets.
- Decide whether document metadata lives only in MongoDB or split store.

## 21. Change Log
- v1.0: Initial implementation-ready design document.
- v1.1: Added implemented frontend UI updates (login-first screen, top bar, about dialog version display, and button hover color behavior).
- v1.2: Added explicit requirements for user self-registration and dedicated left-menu `Documents Management` page with table-based add/delete and duplicate upload prevention.
- v1.3: Updated chat behavior so requests without uploaded/retrievable document context are sent directly to the LLM and the LLM response is returned.
- v1.4: Updated chat mode to streaming and aligned frontend UX to ChatGPT-like chat box without displaying citations or conversation history.
- v1.5: Added UX requirements and implementation for `Thinking......` placeholder and auto-scrolling output panel during streaming.
- v1.6: Updated frontend branding text from DocPilot to SamPilot and moved `New Session` to a pen-icon control above the chat output area with hover label behavior.
- v1.7: Added LangChain agent tools requirements, including `backend/app/tools/` folder, GMT time/date tool, weather-by-city tool, and latest-5 hot news tool sourced from China Daily world news.
- v1.8: Implemented backend LangChain tool agent scaffolding and tools (`current_gmt_time`, `current_weather`, `latest_hot_news`) and integrated tool-intent routing into chat query and stream paths.
- v1.9: Added design requirements to expose RAG query as a LangChain-callable tool and to model all tools as startup-loaded skills via a unified registry.
- v1.10: Implemented unified startup-loaded skills registry, added `rag_query` tool skill, integrated chat routing through skill invocation, and exposed skill-load diagnostics in `/api/v1/health/ready`.

## 22. MCP Servers
- 22-1: Create a MCP server in backend/mcptools/get_url_from_pdf.py, it has the following functions:
  - 22-1-a: function get_urls(file_path:str) -> Dict(strUrl, available: boolean)
  - 22-1-b: urls includes text urls http or https, also includes these hyperlinks.
  - 22-1-b: after getting all the URLs, validate whether URL is network avaialbe or not, and set the avaialbe as boolean and in the return dict.