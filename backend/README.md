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
- `GET /api/v1/chat/stream`
- `POST /api/v1/chat/stream-with-attachment` (NEW: multipart text + file)

## Chat Attachment Configuration (POC Ephemeral Storage)

Environment variables (in `.env`):

- `ATTACHMENT_MAX_SIZE_MB`: Maximum file size for attachments in MB (default: 50)
- `ATTACHMENT_ALLOWED_EXTENSIONS`: Comma-separated list of allowed file extensions (default: pdf,txt,doc,docx,md)

Attachments are stored in ephemeral temp storage during POC; files are automatically cleaned up on process restart.
