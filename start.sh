#!/bin/bash
chmod +x start.sh

echo "Starting Leanext RAG FastAPI Backend..."

export PORT=${PORT:-8000}

echo "➡ Listening on PORT: $PORT"

exec gunicorn app.main:app \
  --workers 1 \
  --worker-class uvicorn.workers.UvicornWorker \
  --timeout 300 \
  --bind 0.0.0.0:$PORT
