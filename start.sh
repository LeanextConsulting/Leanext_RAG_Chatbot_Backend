#!/bin/bash

echo "Starting Leanext RAG Backend..."

# --- 1. SET ENVIRONMENT VARS ---
PORT=${PORT:-8080}

# The expected location of the main Chroma database file in the persistent volume
PERSISTENT_KB_FILE="/mnt/data/chroma_db_leanext/chroma.sqlite3"
# The exact source path inside the Docker image layer: /app/ + /app/chroma_db_leanext
SOURCE_KB_DIR="/app/app/chroma_db_leanext"
PERSISTENT_KB_ROOT_DIR="/mnt/data/chroma_db_leanext"

# --- 2. CHECK AND COPY PRE-BUILT KNOWLEDGE BASE (CRITICAL FIX) ---
# Check if the main Chroma file exists. This is more reliable than checking for a directory.
if [ ! -f "$PERSISTENT_KB_FILE" ]; then
    echo "📦 Persistent Chroma KB file not found. Starting clean copy..."
    
    # A. Ensure the base mount point exists (/mnt/data)
    mkdir -p /mnt/data
    
    # B. [IMPORTANT] Remove any partially created/empty directory first
    if [ -d "$PERSISTENT_KB_ROOT_DIR" ]; then
        echo "   Removing remnant KB directory to ensure a clean copy..."
        rm -rf "$PERSISTENT_KB_ROOT_DIR"
    fi
    
    # C. Execute the copy from the image layer into the persistent volume
    # This copies the entire kb folder, including chroma.sqlite3, into /mnt/data/
    cp -r "$SOURCE_KB_DIR" /mnt/data/

    echo "✅ KB copied to persistent volume. Service will now load collections."
fi

# --- 3. SERVER START ---
# This executes your application, which will now find the KB in the correct location: /mnt/data/chroma_db_leanext
exec gunicorn app.main:app \
    --workers 1 \
    --worker-class uvicorn.workers.UvicornWorker \
    --bind 0.0.0.0:$PORT \
    --timeout 180 \
    --log-level info