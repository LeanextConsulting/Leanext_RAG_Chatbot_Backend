# --- Stage 1: Builder ---
FROM python:3.11-slim as builder

WORKDIR /opt/app

RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        build-essential \
        libgomp1 \
        curl \
    && rm -rf /var/lib/apt/lists/*

# Create Virtual Environment
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Copy dependency files
COPY requirements.txt .
COPY constraints.txt .

# Upgrade pip
RUN pip install --no-cache-dir --upgrade pip

# ✅ CPU Torch only
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu

# ✅ Install all RAG dependencies
RUN pip install --no-cache-dir \
    -r requirements.txt \
    -c constraints.txt

# -----------------------------
# --- Stage 2: Runtime ---
FROM python:3.11-slim

WORKDIR /app

COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY . /app

# ✅ Railway writable storage location for sqlite/chroma
RUN mkdir -p /mnt/data

CMD ["bash", "start.sh"]
