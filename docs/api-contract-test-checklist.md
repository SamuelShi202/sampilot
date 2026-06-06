# DocPilot API Contract Test Checklist (v1)

This checklist validates the implementation against the API contract in `docs/openapi-v1.yaml`.

## 1. Pre-checks

- Ensure services are running:
  - Backend: `http://localhost:8000`
  - Frontend: `http://localhost:8080`
- Start stack:

```bash
docker compose up --build
```

- If auth fails unexpectedly, verify JWT settings and Redis connectivity from `.env.example` values copied into runtime env.

## 2. Health Endpoints

### 2.1 Liveness

```bash
curl -i http://localhost:8000/api/v1/health/live
```

Expected:
- HTTP 200
- Body contains `{"status":"live"}`

### 2.2 Readiness

```bash
curl -i http://localhost:8000/api/v1/health/ready
```

Expected:
- HTTP 200
- Body contains `{"status":"ready"}`

## 3. Auth Flow

### 3.1 Register

```bash
curl -i -X POST http://localhost:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"user@example.com","password":"securePassword123"}'
```

Expected:
- HTTP 200
- `access_token` returned

### 3.2 Login

```bash
curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"user@example.com","password":"securePassword123"}'
```

Expected:
- HTTP 200
- JSON with `access_token` and `token_type`

Save token:

```bash
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"user@example.com","password":"securePassword123"}' | jq -r '.access_token')
```

### 3.3 Refresh

```bash
curl -i -X POST http://localhost:8000/api/v1/auth/refresh \
  -H "Content-Type: application/json" \
  -d '{"email":"user@example.com","password":"securePassword123"}'
```

Expected:
- HTTP 200
- new `access_token`

### 3.4 Logout

```bash
curl -i -X POST http://localhost:8000/api/v1/auth/logout \
  -H "Content-Type: application/json" \
  -d '{"email":"user@example.com","password":"securePassword123"}'
```

Expected:
- HTTP 200
- `{"message":"logged out"}`

## 4. Auth Guard Validation

### 4.1 Call protected endpoint without token

```bash
curl -i http://localhost:8000/api/v1/documents
```

Expected:
- HTTP 401
- Error shape:

```json
{
  "error": {
    "code": "HTTP_ERROR",
    "message": "...",
    "details": {}
  }
}
```

## 5. Document Endpoints

### 5.1 Upload

```bash
curl -i -X POST http://localhost:8000/api/v1/documents/upload \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@./docs/design-doc-v1.md"
```

Expected:
- HTTP 200
- body contains `document_id`, `filename`, `status`

Save id manually from response as `DOC_ID`.

### 5.2 List

```bash
curl -i http://localhost:8000/api/v1/documents \
  -H "Authorization: Bearer $TOKEN"
```

Expected:
- HTTP 200
- array includes uploaded document

### 5.3 Get one

```bash
curl -i http://localhost:8000/api/v1/documents/$DOC_ID \
  -H "Authorization: Bearer $TOKEN"
```

Expected:
- HTTP 200
- matching `document_id`

### 5.4 Re-index

```bash
curl -i -X POST http://localhost:8000/api/v1/documents/$DOC_ID/reindex \
  -H "Authorization: Bearer $TOKEN"
```

Expected:
- HTTP 200
- `{"message":"reindexed"}`

### 5.5 Delete

```bash
curl -i -X DELETE http://localhost:8000/api/v1/documents/$DOC_ID \
  -H "Authorization: Bearer $TOKEN"
```

Expected:
- HTTP 200
- `{"message":"deleted"}`

### 5.6 Get deleted doc

```bash
curl -i http://localhost:8000/api/v1/documents/$DOC_ID \
  -H "Authorization: Bearer $TOKEN"
```

Expected:
- HTTP 404
- error payload shape matches contract

## 6. Chat and Conversations

### 6.1 Query

```bash
curl -i -X POST http://localhost:8000/api/v1/chat/query \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"query":"Summarize the document key points"}'
```

Expected:
- HTTP 200
- response includes `conversation_id`, `answer`, `citations`

Save `conversation_id` as `CONV_ID`.

### 6.2 Query validation failure

```bash
curl -i -X POST http://localhost:8000/api/v1/chat/query \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"query":"   "}'
```

Expected:
- HTTP 400
- error payload with `error.code` and `error.message`

### 6.3 List conversations

```bash
curl -i http://localhost:8000/api/v1/conversations \
  -H "Authorization: Bearer $TOKEN"
```

Expected:
- HTTP 200
- array includes `CONV_ID`

### 6.4 Get conversation

```bash
curl -i http://localhost:8000/api/v1/conversations/$CONV_ID \
  -H "Authorization: Bearer $TOKEN"
```

Expected:
- HTTP 200
- `messages` list present

### 6.5 Delete conversation

```bash
curl -i -X DELETE http://localhost:8000/api/v1/conversations/$CONV_ID \
  -H "Authorization: Bearer $TOKEN"
```

Expected:
- HTTP 200
- `{"message":"deleted"}`

### 6.6 Get deleted conversation

```bash
curl -i http://localhost:8000/api/v1/conversations/$CONV_ID \
  -H "Authorization: Bearer $TOKEN"
```

Expected:
- HTTP 404
- error payload shape matches contract

## 7. Ownership Isolation Check

Create two users and verify cross-user access is denied.

Steps:
- User A: login, create document/conversation, keep ids.
- User B: login, attempt read/delete User A resource ids.

Expected:
- HTTP 404 for cross-user access attempts on document/conversation endpoints.

## 8. Contract Pass Criteria

- All endpoints respond with expected status codes and JSON shapes in `docs/openapi-v1.yaml`.
- Protected endpoints consistently require bearer token.
- Validation and not-found errors follow the `error` envelope.
- Conversation/document ownership isolation works.
