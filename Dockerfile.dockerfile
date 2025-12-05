# Dockerfile
# Use a lightweight Python base image (Python 3.11 matches your runtime.txt)
FROM python:3.11-slim

# Set environment variable for unbuffered output
ENV PYTHONUNBUFFERED 1

# Set the working directory
WORKDIR /app

# --- 1. Prepare Dependencies and Install PyTorch CPU ONLY ---
# Copy dependency files first to maximize Docker layer caching
COPY requirements.txt requirements.txt
COPY constraints.txt constraints.txt

# The crucial step: Install PyTorch CPU-only first. 
# This leverages the dedicated index and prevents downloading the massive GPU files.
# We are installing a generic, stable CPU version (2.3.1).
RUN pip install torch==2.3.1+cpu --index-url https://download.pytorch.org/whl/cpu

# --- 2. Install the Rest of the RAG Dependencies ---
# Install all other packages, using the constraints and linking back to the PyTorch cache.
RUN pip install -r requirements.txt -c constraints.txt --find-links https://download.pytorch.org/whl/cpu

# --- 3. Copy Application Code and Pre-built Data ---
# Copy the rest of the application, including the pre-built chroma_db_leanext
COPY . /app

# --- 4. Define Startup Command ---
# This executes your existing production startup script (Gunicorn/Uvicorn).
CMD ["bash", "start.sh"]