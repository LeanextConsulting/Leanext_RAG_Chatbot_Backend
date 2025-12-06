#!/bin/bash

echo "Starting Leanext RAG Backend..."

# --- 1. SET ENVIRONMENT VARS ---
PORT=${PORT:-8080}

# Define the expected path of the main Chroma database file in the persistent volume
PERSISTENT_KB_FILE="/mnt/data/chroma_db_leanext/chroma.sqlite3"
# Source path of the pre-built KB inside the Docker image layer
SOURCE_KB_DIR="/app/app/chroma_db_leanext"
PERSISTENT_KB_ROOT_DIR="/mnt/data/chroma_db_leanext"

# --- 2. CHECK AND COPY PRE-BUILT KNOWLEDGE BASE (CRITICAL FIX) ---
# Check if the main KB file exists in the persistent storage.
if [ ! -f "$PERSISTENT_KB_FILE" ]; then
    echo "📦 Persistent Chroma KB file not found. Starting clean copy..."
    
    # A. Ensure the base mount point exists
    mkdir -p /mnt/data
    
    # B. DELETE any remnant directory from failed runs to ensure clean copy
    if [ -d "$PERSISTENT_KB_ROOT_DIR" ]; then
        echo "   Removing remnant KB directory..."
        rm -rf "$PERSISTENT_KB_ROOT_DIR"
    fi
    
    # C. Copy the entire pre-built KB folder from the image layer to the persistent volume
    # This copies the SOURCE_KB_DIR structure INTO the /mnt/data directory.
    cp -r "$SOURCE_KB_DIR" /mnt/data/

    echo "✅ KB copied to persistent volume: $PERSISTENT_KB_ROOT_DIR"
fi

# --- 3. SERVER START ---
# This executes your application, which will now find the KB in the correct location: /mnt/data/chroma_db_leanext
exec gunicorn app.main:app \
    --workers 1 \
    --worker-class uvicorn.workers.UvicornWorker \
    --bind 0.0.0.0:$PORT \
    --timeout 180 \
    --log-level info