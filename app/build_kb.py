"""
Leanext RAG — Production Knowledge Base Builder (Local Only)

This script:
- Crawls Leanext website (static-only, safe, lightweight)
- Extracts clean text content
- Chunks text
- Generates embeddings
- Builds /app/chroma_db_leanext (Chroma Persistent DB)
- Builds FAQ suggestion index
- NEVER runs on Render. Only run this locally.

Usage:
    python app/build_kb.py --build
"""

import os
import time
import json
import argparse
import hashlib
import logging
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urldefrag, urlparse
from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction
import chromadb

# --- Load configuration from Day_19_A ---
from app.Day_19_A import (
    BASE_URL, URL_PATHS, CHUNK_SIZE, OVERLAP,
    CHROMA_DB_PATH, COLLECTION_NAME,
    EMBEDDING_MODEL_NAME, CRAWLER_USER_AGENT,
    SITEMAP_URL, CRAWLER_CACHE_DIR,
    FAQ_COLLECTION_NAME, FAQ_SEED_QUESTIONS
)

logging.basicConfig(level=logging.INFO, format='[%(levelname)s] %(message)s')

# -------------------------------------------------
# Utility helpers
# -------------------------------------------------

def normalize_url(url):
    """Normalize URL, remove fragments + tracking params, unify format."""
    url = urldefrag(url)[0]
    parsed = urlparse(url)
    clean_query = ""
    return parsed._replace(query=clean_query).geturl().rstrip("/")


def is_internal(url):
    """Check if URL belongs to the Leanext domain."""
    if any(url.startswith(x) for x in ["mailto:", "tel:", "javascript:"]):
        return False
    parsed = urlparse(url)
    if BASE_URL.replace("https://", "").replace("/", "") not in parsed.netloc:
        return False
    return True


def fetch_sitemap(url):
    """Try loading sitemap.xml for initial URLs."""
    try:
        r = requests.get(url, timeout=10)
        r.raise_for_status()
        soup = BeautifulSoup(r.content, "xml")
        urls = [normalize_url(x.text) for x in soup.find_all("loc")]
        if urls:
            logging.info(f"Sitemap loaded: {len(urls)} URLs")
        return urls
    except Exception as e:
        logging.warning(f"Sitemap fetch failed: {e}")
        return []


def fetch_page(url):
    """Simple static GET request (no JS rendering)."""
    try:
        r = requests.get(url, headers={"User-Agent": CRAWLER_USER_AGENT}, timeout=10)
        r.raise_for_status()
        return r.text, normalize_url(r.url)
    except Exception as e:
        logging.warning(f"Fetch failed [{url}]: {e}")
        return None, url


def extract_text_and_metadata(html, url):
    """Pull meaningful text from the page."""
    soup = BeautifulSoup(html, "html.parser")

    title = soup.find("title").text.strip() if soup.find("title") else "No Title"

    # Try selecting main content
    main = soup.find("main") or soup.find("article") or soup.find("body") or soup

    texts = []
    for tag in main.find_all(["h1", "h2", "h3", "p", "li"]):
        txt = tag.get_text(" ", strip=True)
        if len(txt.split()) > 3:
            texts.append(txt)

    extracted = "\n".join(texts)

    # Collect internal links
    internal_links = set()
    for a in soup.find_all("a", href=True):
        full = normalize_url(urljoin(url, a["href"]))
        if is_internal(full):
            internal_links.add(full)

    metadata = {
        "url": url,
        "canonical": url,
        "title": title,
        "path": urlparse(url).path.strip("/") or "home",
        "headings": []
    }

    return extracted, metadata, internal_links


def chunk_text(text, metadata):
    """Chunk text into overlapping slices for RAG."""
    words = text.split()
    chunks = []
    start = 0
    counter = 0

    while start < len(words):
        end = start + CHUNK_SIZE
        part = " ".join(words[start:end])

        chunk_id = f"{metadata['path']}_{counter}_{hashlib.sha1(part.encode()).hexdigest()[:6]}"

        chunks.append({
            "id": chunk_id,
            "text": part,
            "url": metadata["url"],
            "canonical": metadata["canonical"],
            "title": metadata["title"],
            "path": metadata["path"],
            "headings": metadata.get("headings", [])
        })

        counter += 1
        start += (CHUNK_SIZE - OVERLAP)

    return chunks


# -------------------------------------------------
# Main Crawling Logic
# -------------------------------------------------

def crawl_all():
    """Lightweight BFS crawler."""
    logging.info("Starting local crawl...")

    sitemap_urls = fetch_sitemap(SITEMAP_URL)
    if sitemap_urls:
        queue = sitemap_urls
    else:
        queue = [BASE_URL + p for p in URL_PATHS]

    queue = [normalize_url(u) for u in queue]
    visited = set()
    all_chunks = []

    while queue:
        url = queue.pop(0)

        if url in visited:
            continue
        visited.add(url)

        html, final_url = fetch_page(url)
        if not html:
            continue

        # Save raw HTML
        try:
            h = hashlib.sha256(final_url.encode()).hexdigest()
            with open(os.path.join(CRAWLER_CACHE_DIR, f"{h}.html"), "w") as f:
                f.write(html)
        except:
            pass

        text, meta, links = extract_text_and_metadata(html, final_url)

        if text.strip():
            cks = chunk_text(text, meta)
            all_chunks.extend(cks)
            logging.info(f"Indexed {len(cks)} chunks from {final_url}")

        # Add new links
        for l in links:
            if l not in visited:
                queue.append(l)

        time.sleep(0.2)

    logging.info(f"Total chunks collected: {len(all_chunks)}")
    return all_chunks


# -------------------------------------------------
# Build Main Chroma DB
# -------------------------------------------------

def build_main_kb():
    """Creates main ChromaDB for RAG."""
    chunks = crawl_all()
    if not chunks:
        logging.error("No chunks found — aborting.")
        return

    # Ensure output directory exists
    os.makedirs("app/chroma_db_leanext", exist_ok=True)

    logging.info("Building ChromaDB...")
    client = chromadb.PersistentClient(path="app/chroma_db_leanext")

    try:
        client.delete_collection(COLLECTION_NAME)
    except:
        pass

    embed_fn = SentenceTransformerEmbeddingFunction(model_name=EMBEDDING_MODEL_NAME)

    col = client.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
        embedding_function=embed_fn,
    )

    col.add(
        ids=[c["id"] for c in chunks],
        documents=[c["text"] for c in chunks],
        metadatas=[
            {
                "url": c["url"],
                "canonical": c["canonical"],
                "title": c["title"],
                "path": c["path"],
                "headings": json.dumps(c["headings"])
            } for c in chunks
        ]
    )

    logging.info(f"Main KB built successfully with {col.count()} chunks.")


# -------------------------------------------------
# Build FAQ Suggestion Collection
# -------------------------------------------------

def build_faq_collection():
    logging.info("Building FAQ suggestion index...")

    os.makedirs("app/chroma_db_leanext", exist_ok=True)
    client = chromadb.PersistentClient(path=f"app/{CHROMA_DB_PATH}")

    try:
        client.delete_collection(FAQ_COLLECTION_NAME)
    except:
        pass

    embed_fn = SentenceTransformerEmbeddingFunction(model_name=EMBEDDING_MODEL_NAME)

    col = client.get_or_create_collection(
        name=FAQ_COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
        embedding_function=embed_fn,
    )

    ids = [f"faq_{i}" for i in range(len(FAQ_SEED_QUESTIONS))]

    col.add(
        ids=ids,
        documents=FAQ_SEED_QUESTIONS,
        metadatas=[{"question": q} for q in FAQ_SEED_QUESTIONS]
    )

    logging.info(f"FAQ collection built with {col.count()} items.")


# -------------------------------------------------
# CLI
# -------------------------------------------------

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--build", action="store_true", help="Rebuild full KB (local only).")
    args = parser.parse_args()

    if args.build:
        build_main_kb()
        build_faq_collection()
        logging.info("All indexing completed.")


if __name__ == "__main__":
    main()
