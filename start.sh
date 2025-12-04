#!/bin/bash

# Render provides its own environment. Do NOT activate local venv.
echo "Starting Leanext RAG FastAPI Server..."

# Default port fallback for local testing (Render injects $PORT automatically)
PORT=${PORT:-8000}

# Start FastAPI using uvicorn
exec uvicorn app.main:app \
    --host 0.0.0.0 \
    --port $PORT \
    --proxy-headers \
    --no-access-log
