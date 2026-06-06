# DocPilot Backend

FastAPI backend for DocPilot RAG.

## Run locally

```bash
python -m venv .venv
.venv\\Scripts\\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

## Environment

Copy root `.env.example` to `.env` and set values.

## Main endpoints

- `GET /api/v1/health/live`
- `GET /api/v1/health/ready`
- `POST /api/v1/auth/login`
- `POST /api/v1/documents/upload`
- `POST /api/v1/chat/query`
