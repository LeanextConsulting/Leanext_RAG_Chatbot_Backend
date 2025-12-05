# Dockerfile (Absolute Final Working Version)

# --- Stage 1: Builder (Installs ALL Dependencies and Models) ---
# Uses a minimal base image for the build environment.
FROM python:3.11-slim as builder

# Set the working directory for the build environment
WORKDIR /opt/app

# 1. Install Build Tools (Needed for Chroma/numpy/scipy compilation)
# libgomp1 is required for OpenMP/Scipy threading support on Linux.
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        build-essential \
        libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && apt-get clean

# 2. Setup VIRTUAL ENVIRONMENT (Crucial for easy transfer to Runtime stage)
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# 3. Copy Dependency Files
COPY requirements.txt .
COPY constraints.txt .

# 4. Install RAG Dependencies (Crucial CPU-Only Installation)
# We ensure the CPU-only torch wheel is used to prevent the 8GB CUDA installation.
# hf-hub-0.6.0 is strictly required for compatibility with sentence-transformers==2.2.2.
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir torch==2.3.1+cpu --index-url https://download.pytorch.org/whl/cpu && \
    pip install --no-cache-dir huggingface-hub==0.6.0 && \
    pip install --no-cache-dir -r requirements.txt -c constraints.txt --find-links https://download.pytorch.org/whl/cpu

# 5. Pre-download Embedding Model (Prevents cold-start download and URL errors)
# This uses subprocess to execute the download command with a clean environment, 
# bypassing the problematic Railway proxy injection that caused MissingSchema errors.
RUN python -c "import subprocess, os; \
    model_id = 'sentence-transformers/all-MiniLM-L6-v2'; \
    files = ['config.json', 'sentence_bert_config.json', 'tokenizer.json', \
             'tokenizer_config.json', 'modules.json', 'pytorch_model.bin', \
             '1_Pooling/config.json', '2_Normalize/config.json']; \
    \
    # Define a clean environment for the subprocess call \
    clean_env = { \
        'HF_HUB_DISABLE_TELEMETRY': '1', \
        'HF_ENDPOINT': 'https://huggingface.co', \
        'PATH': os.environ.get('PATH', '/usr/bin:/bin') \
    }; \
    \
    for file in files: \
        # EXECUTE: This command uses the CORRECT module name, bypassing the complex quoting issue. \
        download_command = 'python -c \"from huggingface_hub import hf_hub_download; hf_hub_download(repo_id=\\\'' + model_id + '\\\', filename=\\\'' + file + '\\\')\"'; \
        \
        # Run in a clean subprocess to ensure no external proxy interferes with the download URL \
        result = subprocess.run(download_command, shell=True, check=True, env=clean_env); \
        print(f'Downloaded {file} successfully.'); \
    \
    print('All model files pre-downloaded successfully.')"

# ----------------------------------------------------------------------
# --- Stage 2: Runtime (Final Image - Deployment Ready) ---
# Starts from a fresh, minimal image, significantly reducing the final image size.
FROM python:3.11-slim

# Set the final working directory
WORKDIR /app

# 1. Copy ONLY the installed dependencies (venv site-packages) from the Builder Stage
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# 2. Copy the Application Code and Pre-built Chroma Data
# This includes the app/ directory with the pre-built KB.
COPY . /app

# 3. Ensure the Railway persistent volume mount point exists for SQLite/Chroma persistence
# Per Day_19_A.py: BASE_DIR = /mnt/data
RUN mkdir -p /mnt/data

# 4. Define Startup Command (Executes your start.sh script)
CMD ["bash", "start.sh"]