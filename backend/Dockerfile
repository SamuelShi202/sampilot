FROM python:3.11-slim

WORKDIR /app

ARG HTTP_PROXY=http://10.144.1.10:8080
ARG HTTPS_PROXY=http://10.144.1.10:8080

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY requirements.txt .
#RUN pip install --no-cache-dir -r requirements.txt
RUN HTTP_PROXY=${HTTP_PROXY} HTTPS_PROXY=${HTTPS_PROXY} pip install -r requirements.txt

# Warm Chroma ONNX cache at build time to avoid first-run download.
RUN HTTP_PROXY=${HTTP_PROXY} HTTPS_PROXY=${HTTPS_PROXY} python -c "from pathlib import Path; from chromadb.utils import embedding_functions; ef=embedding_functions.ONNXMiniLM_L6_V2(); ef(['warmup']); p=Path('/root/.cache/chroma/onnx_models/all-MiniLM-L6-v2/onnx.tar.gz'); assert p.exists(), f'Missing expected model cache file: {p}'"

COPY app ./app

EXPOSE 8005

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8005"]
