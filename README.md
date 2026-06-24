# SamPilot

SamPilot is a web-based AI agent with separated frontend and backend services.
Current functions:
1. Chat with SamPilot
2. SamPilot has the following tools:
   1) Get current time (key work: current time)
   2) Get current date (key word: current date)
   3) Get top news which from China Daily (key word: top news)
   4) RAG query (Upload PDF document first, for exampl, uploaded harry potter, 
      first ask who is harry potter, then answer is from LLM,
      then ask "Use RAG, who is harry potter", the answer will be from the uploaded document)
   5) MCP tools to get all the URLs from the attached PDF, and validate its availability
   6) Frontend input box add functions to upload PDF, select supported skills and tools.
Future may have:
1. Upload customized SKILLs
2. Set automatical tasks

## Stack

- Frontend: React + Vite, served by NGINX
- Backend: Python FastAPI + LangChain
- LLM: Volcengine Doubao (ARK)
- Vector store: Chroma
- Persistent chat history: MongoDB
- Session store: Redis
- Primary UI color: `#005AFF`

## Project Structure

- `frontend/` React application and NGINX runtime
- `backend/` FastAPI REST API and RAG services
- `docs/` design and planning documents

## Quick Start (Docker Compose)

```bash
docker compose up --build
```

### Proxy For Image Download Only

Use proxy only when downloading images, then run containers without proxy:

```powershell
./scripts/pull-images-with-proxy.ps1
docker compose up --build
```

You can also pass a custom proxy URL:

```powershell
./scripts/pull-images-with-proxy.ps1 -ProxyUrl "http://x.x.x.x:8080"
```

Services:
- Frontend: `http://localhost:8080`
- Backend: `http://localhost:8000`
- Chroma: `http://localhost:8001`

Note: production must be HTTPS-only, typically via reverse proxy/ingress with TLS.

## Service Operations (Docker Compose)

### Rebuild Image

Rebuild backend image only:

```bash
docker compose build backend
```

Rebuild all service images:

```bash
docker compose build
```

### Stop / Start / Restart Services

Stop backend service:

```bash
docker compose stop backend
```

Start backend service:

```bash
docker compose start backend
```

Restart backend service:

```bash
docker compose restart backend
```

Stop all services:

```bash
docker compose stop
```

Start all services:

```bash
docker compose start
```

Restart all services:

```bash
docker compose restart
```

### Rebuild And Recreate Backend In One Flow

```bash
docker compose build backend
docker compose up -d --force-recreate backend
```
