# --- Stage 1: Builder ---
FROM python:3.11-slim as builder

WORKDIR /opt/app

# Install only what is REQUIRED for CPU wheels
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

# ✅ Correct CPU Torch install (Railway compatible)
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu

# ✅ Install HuggingFace + RAG dependencies correctly
RUN pip install --no-cache-dir \
    huggingface-hub==0.20.3 \
    -r requirements.txt -c constraints.txt


# 5. Pre-download Embedding Model (Proxy-safe, no subprocess, no shell escaping)
RUN python - <<EOF
import os
from huggingface_hub import hf_hub_download

os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
os.environ["HF_ENDPOINT"] = "https://huggingface.co"

model_id = "sentence-transformers/all-MiniLM-L6-v2"

files = [
    "config.json",
    "sentence_bert_config.json",
    "tokenizer.json",
    "tokenizer_config.json",
    "modules.json",
    "pytorch_model.bin",
    "1_Pooling/config.json",
    "2_Normalize/config.json"
]

for file in files:
    hf_hub_download(repo_id=model_id, filename=file)
    print(f"Downloaded {file} successfully.")

print("All model files pre-downloaded successfully.")
EOF


# ----------------------------------------------------------------------

# --- Stage 2: Runtime ---
FROM python:3.11-slim

WORKDIR /app

# Copy virtual env
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Copy application code
COPY . /app

# ✅ Railway persistent volume path
RUN mkdir -p /mnt/data

# ✅ Correct startup command
CMD ["bash", "start.sh"]
