#!/bin/bash

echo "Starting Leanext RAG Backend..."

# --- 1. SET ENVIRONMENT VARS ---
PORT=${PORT:-8080}

# Define the source (read-only in the Docker image) and the expected persistent file location
# The source is /app/app/ because the Dockerfile sets WORKDIR /app and the Python code is in /app/app
PERSISTENT_KB_FILE="/mnt/data/chroma_db_leanext/chroma.sqlite3"
SOURCE_KB_DIR="/app/app/chroma_db_leanext"

# --- 2. CHECK AND COPY PRE-BUILT KNOWLEDGE BASE (CRUCIAL FIX) ---
# Check if the main KB file exists in the persistent storage.
# This ensures the copy only runs once (on first startup or if the volume is wiped).
if [ ! -f "$PERSISTENT_KB_FILE" ]; then
    echo "📦 Persistent Chroma KB file not found. Starting initial copy..."
    
    # 1. Create the base persistent mount point
    mkdir -p /mnt/data
    
    # 2. Copy the entire pre-built KB folder from the image layer to the persistent volume
    # This copies everything inside the Chroma directory (including chroma.sqlite3)
    cp -r "$SOURCE_KB_DIR" /mnt/data/
    
    # NOTE: The destination path automatically becomes /mnt/data/chroma_db_leanext/

    echo "✅ KB copied to persistent volume. Service will now load collections."
fi

# --- 3. SERVER START ---
# This executes your application, which will now find the KB in /mnt/data/
exec gunicorn app.main:app \
    --workers 1 \
    --worker-class uvicorn.workers.UvicornWorker \
    --bind 0.0.0.0:$PORT \
    --timeout 180 \
    --log-level info