#!/bin/bash

echo "Starting Leanext RAG Backend..."

PORT=${PORT:-8000}

exec gunicorn app.main:app \
    --workers 1 \
    --worker-class uvicorn.workers.UvicornWorker \
    --bind 0.0.0.0:$PORT \
    --timeout 180 \
    --log-level info
