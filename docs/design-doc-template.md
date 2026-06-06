# DocPilot Design Document Template (v1)

## 1. Document Information
- Version: v0.1
- Author:
- Reviewers:
- Created Date: 2026-06-04
- Scope: DocPilot v1

## 2. Background and Objectives
### 2.1 Background
- Explain why DocPilot is needed (business problem, user pain points, current solution gaps).

### 2.2 Goals
- G1: Provide document question-answering capability (RAG).
- G2: Ensure answers are traceable with source citations.
- G3: Support separated frontend/backend deployment with HTTPS-only external access.

### 2.3 Non-Goals
- N1: No multimodal input (image/audio/video) in v1.
- N2: No token streaming response in v1.
- N3: No hybrid retrieval in v1 (semantic-only).

## 3. Requirements Summary
### 3.1 Functional Requirements
- FR1: User registration/login with JWT authentication.
- FR2: Document upload, indexing, deletion, and re-indexing.
- FR3: Chat-based Q&A (DeepSeek + LangChain + Chroma).
- FR4: Persistent conversation history (MongoDB).
- FR5: Session lifecycle management (Redis).

### 3.2 Non-Functional Requirements
- NFR1: p95 response time target.
- NFR2: Availability target (for example 99.5%).
- NFR3: Security target (HTTPS-only, auth, rate limiting).

## 4. System Architecture
### 4.1 High-Level Architecture
```mermaid
flowchart LR
  U[User Browser] -->|HTTPS| FE[Frontend React on NGINX]
  FE -->|REST HTTPS| BE[FastAPI Backend]
  BE --> LC[LangChain Pipeline]
  LC --> DS[DeepSeek API]
  LC --> CH[Chroma Vector Store]
  BE --> MO[MongoDB Chat History]
  BE --> RE[Redis Session Store]
```

### 4.2 Component Responsibilities
- Frontend (React): UI rendering, state management, backend API calls.
- Backend (FastAPI): authentication, document processing, RAG orchestration, citation output.
- LangChain: document splitting, retrieval chain orchestration, prompt composition.
- Chroma: vector indexing and semantic retrieval.
- MongoDB: persistent conversation history.
- Redis: session lifecycle and token/session state.

## 5. Detailed Module Design
### 5.1 Frontend Modules
- auth: login/register, token refresh, logout.
- chat: input composer, message list, citation rendering.
- documents: upload, list, delete, re-index.
- conversations: conversation history list and detail view.

### 5.2 Backend Modules
- api routers: auth/documents/chat/conversations/health.
- services: ingestion/retrieval/chat/session/auth.
- integrations: deepseek/chroma/mongo/redis.
- rag: prompts/chains/chunking.

## 6. Core Flow Design
### 6.1 Document Upload and Indexing Flow
```mermaid
sequenceDiagram
  participant C as Client
  participant API as FastAPI
  participant ING as Ingestion Service
  participant CH as Chroma
  C->>API: Upload document
  API->>ING: Parse and chunk
  ING->>CH: Write vectors and metadata
  CH-->>API: Index complete
  API-->>C: status=Indexed
```

### 6.2 Chat Q&A Flow
```mermaid
sequenceDiagram
  participant C as Client
  participant API as FastAPI
  participant RET as Retrieval
  participant DS as DeepSeek
  participant MO as MongoDB
  C->>API: Ask question (conversation_id, query)
  API->>RET: Semantic retrieval top-k
  RET-->>API: context chunks
  API->>DS: Prompt with context
  DS-->>API: answer
  API->>MO: Persist message + citations
  API-->>C: answer + citations
```

## 7. API Design
### 7.1 Endpoint List
- POST /api/v1/auth/register
- POST /api/v1/auth/login
- POST /api/v1/auth/refresh
- POST /api/v1/auth/logout
- POST /api/v1/documents/upload
- GET /api/v1/documents
- DELETE /api/v1/documents/{document_id}
- POST /api/v1/documents/{document_id}/reindex
- POST /api/v1/chat/query
- GET /api/v1/conversations
- GET /api/v1/conversations/{conversation_id}
- GET /api/v1/health/live
- GET /api/v1/health/ready

### 7.2 Key Request/Response Examples
#### Chat Query Request
```json
{
  "conversation_id": "optional-id",
  "query": "Summarize the key conclusions of this document"
}
```

#### Chat Query Response
```json
{
  "conversation_id": "conv_123",
  "answer": "...",
  "citations": [
    {"document_id": "doc_1", "chunk_id": "chunk_9", "source": "fileA.pdf#p3"}
  ],
  "request_id": "req_abc"
}
```

## 8. Data Design
### 8.1 MongoDB (Persistent History)
- conversations
  - conversation_id, owner_user_id, title, created_at, updated_at
- messages
  - message_id, conversation_id, role, content, citations, token_usage, created_at

### 8.2 Redis (Sessions)
- session:{session_id}
  - user_id, expires_at, token_jti, status

### 8.3 Chroma (Vectors)
- collection: docpilot_chunks
  - id = chunk_id
  - embedding
  - metadata: document_id, source_ref, page_or_section, owner_user_id

## 9. Security Design
- HTTPS-only (TLS enforced at gateway/ingress).
- JWT authentication, user-level data isolation.
- CORS allowlist.
- Upload file type and file size limits.
- Rate limiting by IP/user.
- DeepSeek key stays backend-only and is never exposed to frontend.

## 10. Observability and Operations
- Logs: structured logs + request_id.
- Metrics: API latency, error rate, indexing success rate, retrieval latency.
- Health checks: live/ready.
- Alerts: 5xx spikes, dependency failures, abnormal indexing failure rate.

## 11. Testing and Acceptance
### 11.1 Test Strategy
- Unit tests: chunking, retrieval, session, auth.
- Integration tests: FastAPI + Chroma/Mongo/Redis.
- E2E tests: full flow from upload to grounded answer.

### 11.2 Acceptance Criteria
- AC1: User can login, upload, ask, and receive answer with citations.
- AC2: Conversation history is visible after refresh or re-login.
- AC3: Protected endpoints return 401/403 when unauthenticated.
- AC4: Plain HTTP is denied or redirected.

## 12. Risks and Mitigations
- R1: Low retrieval recall -> tune chunking policy and top-k.
- R2: High response latency -> improve caching and concurrency.
- R3: Uneven document quality -> add preprocessing and retry handling.

## 13. Milestones
- M1: Base framework and health checks complete.
- M2: Auth and session management complete.
- M3: Upload/index + retrieval Q&A complete.
- M4: Persistent history + frontend history view complete.
- M5: Security hardening, load test, and release readiness.

## 14. Review Checklist
- Architecture review: clear boundaries and dependencies.
- Security review: auth, secrets, TLS, and rate limiting.
- Performance review: key path meets NFR targets.
- Operations review: logs, monitoring, and alerting are complete.

## 15. Change Log
- v0.1: Initial template.
