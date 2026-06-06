# DocPilot Initial Folder-Level Scaffold Plan

This document defines the initial repository scaffold for a separated frontend/backend web application.

## Repository Layout

```text
DocPilot/
  frontend/
    public/
    src/
      app/
      pages/
      features/
        auth/
        chat/
        documents/
        conversations/
      components/
        ui/
        layout/
      services/
      hooks/
      store/
      styles/
      types/
      utils/
    tests/
      unit/
      integration/
      e2e/
    nginx/
    scripts/
    Dockerfile
    package.json
    README.md

  backend/
    app/
      api/
        v1/
          routers/
          schemas/
      core/
      models/
      services/
        auth/
        sessions/
        ingestion/
        retrieval/
        chat/
      integrations/
        deepseek/
        chroma/
        mongo/
        redis/
      rag/
        chains/
        prompts/
        chunking/
      workers/
      utils/
      main.py
    tests/
      unit/
      integration/
      e2e/
    scripts/
    alembic/
    Dockerfile
    requirements.txt
    README.md

  infra/
    compose/
    nginx/
    env/

  docs/
    scaffold-plan.md
    api-contract/
    adr/

  .gitignore
  README.md
```

## Frontend Folder Intent (React)

- `src/app/`: app bootstrap, route setup, providers.
- `src/pages/`: top-level route screens.
- `src/features/auth/`: login/register/refresh/logout UI and API hooks.
- `src/features/chat/`: chat composer, message list, citation rendering.
- `src/features/documents/`: upload/list/delete/reindex UI.
- `src/features/conversations/`: history list and conversation detail.
- `src/components/ui/`: reusable low-level components.
- `src/components/layout/`: shell, header, sidebar, page wrappers.
- `src/services/`: API client and endpoint wrappers.
- `src/hooks/`: reusable frontend hooks.
- `src/store/`: app state (auth/session/conversation).
- `src/types/`: API and domain type contracts.
- `src/utils/`: shared helpers (formatting, validation).
- `nginx/`: frontend runtime server config.

## Backend Folder Intent (FastAPI + LangChain)

- `app/api/v1/routers/`: REST routes for auth/documents/chat/conversations/health.
- `app/api/v1/schemas/`: request/response contracts.
- `app/core/`: settings, dependency wiring, security config.
- `app/models/`: persistence models and data structures.
- `app/services/auth/`: JWT auth logic.
- `app/services/sessions/`: Redis session lifecycle.
- `app/services/ingestion/`: parse and chunk document workflows.
- `app/services/retrieval/`: Chroma retrieval operations.
- `app/services/chat/`: chat orchestration and response assembly.
- `app/integrations/deepseek/`: DeepSeek API client wrappers.
- `app/integrations/chroma/`: Chroma collection/index adapters.
- `app/integrations/mongo/`: MongoDB chat history adapters.
- `app/integrations/redis/`: Redis adapters for sessions/cache.
- `app/rag/chains/`: LangChain chain definitions.
- `app/rag/prompts/`: prompt templates.
- `app/rag/chunking/`: chunking policies.
- `app/workers/`: async background tasks for ingestion/reindex.
- `app/main.py`: FastAPI application entrypoint.

## Infra and Cross-Cutting

- `infra/compose/`: local compose definitions for frontend/backend/chroma/mongo/redis.
- `infra/nginx/`: TLS and reverse-proxy deployment templates.
- `infra/env/`: sample env files per environment profile.
- `docs/api-contract/`: OpenAPI and endpoint contracts.
- `docs/adr/`: architecture decision records.

## First Implementation Sequence

1. Initialize `frontend/` and `backend/` as independent buildable services.
2. Add backend health endpoints and frontend shell pages.
3. Add auth flow (JWT + Redis sessions).
4. Add document upload + indexing pipeline (LangChain + Chroma).
5. Add chat query endpoint with citation response contract.
6. Add persistent history in MongoDB and frontend conversation history pages.
7. Add container build and HTTPS ingress wiring.

## Ownership Boundaries

- Frontend owns UI rendering, user interaction, and API consumption.
- Backend owns all model/API keys, retrieval logic, and security decisions.
- Redis is session-state only; MongoDB is durable chat history store.
- Chroma is retrieval index store and should not be treated as source-of-truth metadata.
