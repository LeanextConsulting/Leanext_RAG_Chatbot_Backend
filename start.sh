#!/bin/bash

echo "Starting Leanext RAG Backend..."

# --- 1. SET ENVIRONMENT VARS ---
PORT=${PORT:-8080}

# Define the expected path of the main Chroma file in the persistent volume
PERSISTENT_KB_FILE="/mnt/data/chroma_db_leanext/chroma.sqlite3"
SOURCE_KB_DIR="/app/app/chroma_db_leanext"

# --- 2. CHECK AND COPY PRE-BUILT KNOWLEDGE BASE (CRUCIAL FIX) ---
# Check if the main KB file exists in the persistent storage.
if [ ! -f "$PERSISTENT_KB_FILE" ]; then
    echo "📦 Persistent Chroma KB file not found. Starting initial copy..."
    
    # 1. Ensure the base mount point exists
    mkdir -p /mnt/data
    
    # 2. Copy the entire pre-built KB folder from the image layer to the persistent volume
    # This copies /app/app/chroma_db_leanext to /mnt/data/
    cp -r "$SOURCE_KB_DIR" /mnt/data/

    echo "✅ KB copied to persistent volume."
fi

# --- 3. SERVER START ---
# This executes your application, which will now find the KB in /mnt/data/
exec gunicorn app.main:app \
    --workers 1 \
    --worker-class uvicorn.workers.UvicornWorker \
    --bind 0.0.0.0:$PORT \
    --timeout 180 \
    --log-level info