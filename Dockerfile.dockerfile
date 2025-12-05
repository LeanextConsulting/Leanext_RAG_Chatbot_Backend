# Dockerfile

# --- Stage 1: Builder (Installs ALL Dependencies) ---
# Use a Python 3.11 base image that's good for building.
FROM python:3.11-slim as builder

# Set the working directory for the build environment
WORKDIR /opt/app

# 1. Install Build Tools (Needed for compiling Chroma/Numpy/Scipy)
# Using a single RUN command saves Docker layers.
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        build-essential \
        libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && apt-get clean

# 2. Setup VIRTUAL ENVIRONMENT
# Creates an isolated environment to easily copy later.
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# 3. Copy Dependency Files
COPY requirements.txt .
COPY constraints.txt .

# 4. Install RAG Dependencies (Crucial CPU-Only Installation)
# We use --no-cache-dir to minimize build cache size
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir torch==2.3.1+cpu --index-url https://download.pytorch.org/whl/cpu && \
    pip install --no-cache-dir -r requirements.txt -c constraints.txt --find-links https://download.pytorch.org/whl/cpu

# 5. Pre-download Embedding Model (Prevents cold-start download)
RUN python -c "import os; \
    os.environ.pop('HF_ENDPOINT', None); \
    os.environ.pop('HF_HUB_ENDPOINT', None); \
    os.environ.pop('http_proxy', None); \
    os.environ.pop('https_proxy', None); \
    os.environ['HF_ENDPOINT'] = 'https://huggingface.co'; \
    from sentence_transformers import SentenceTransformer; \
    SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')"
    
# ----------------------------------------------------------------------
# --- Stage 2: Runtime (Final Image - Smallest Possible Size) ---
# Start from a clean, fresh, minimal base image
FROM python:3.11-slim

WORKDIR /app

# 1. Copy ONLY the Installed Dependencies (the venv site-packages) from the Builder Stage
# This discards the ~8GB of build tools, source code, and apt cache.
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# 2. Copy the Application Code and Pre-built Chroma Data
# This includes app/, start.sh, and the pre-built KB files.
COPY . /app

# 3. Final Health Check (Ensure Chroma's volume path exists)
RUN mkdir -p /mnt/data

# 4. Define Startup Command
CMD ["bash", "start.sh"]