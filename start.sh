#!/bin/bash

echo "Starting Leanext RAG Backend..."

# --- 1. SET ENVIRONMENT VARS ---
# Set the port variable for Gunicorn
PORT=${PORT:-8080}

# Define the source (read-only in the Docker image) and destination (persistent volume)
PERSISTENT_KB_DIR="/mnt/data/chroma_db_leanext"
SOURCE_KB_DIR="/app/app/chroma_db_leanext"

# --- 2. CHECK AND COPY PRE-BUILT KNOWLEDGE BASE (CRUCIAL FIX) ---
# If the KB directory does NOT exist in the persistent storage, copy it from the source.
if [ ! -d "$PERSISTENT_KB_DIR" ]; then
    echo "📦 Persistent Chroma KB not found at $PERSISTENT_KB_DIR. Starting initial copy..."
    
    # 1. Create the base directory if missing (e.g., /mnt/data)
    mkdir -p /mnt/data
    
    # 2. Copy the entire pre-built KB from the image layer to the persistent volume
    cp -r "$SOURCE_KB_DIR" /mnt/data/

    # Ensure all SQLite files use the correct persistent paths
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
    