"""
Leanext RAG — Production Knowledge Base Builder (LOCAL ONLY)

This script:
- Crawls Leanext website (static only)
- Extracts text
- Chunks content
- Generates embeddings
- Builds persistent ChromaDB at: app/chroma_db_leanext/
- Builds FAQ suggestion index
- NEVER runs on Railway or Render.

Run locally only:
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

import chromadb
from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction

# ---- Config values ----
from app.Day_19_A import (
    BASE_URL, URL_PATHS,
    CHUNK_SIZE, OVERLAP,
    CHROMA_DB_PATH, COLLECTION_NAME,
    EMBEDDING_MODEL_NAME, CRAWLER_USER_AGENT,
    SITEMAP_URL, CRAWLER_CACHE_DIR,
    FAQ_COLLECTION_NAME, FAQ_SEED_QUESTIONS
)

logging.basicConfig(level=logging.INFO, format='[%(levelname)s] %(message)s')


# ============================================================
# Helpers
# ============================================================

def normalize_url(url: str) -> str:
    """Strip fragments, unify URL formatting."""
    url = urldefrag(url)[0]
    parsed = urlparse(url)
    return parsed._replace(query="").geturl().rstrip("/")


def is_internal(url: str) -> bool:
    """Check if link belongs to the Leanext domain."""
    if url.startswith(("mailto:", "tel:", "javascript:")):
        return False

    parsed = urlparse(url)
    host = BASE_URL.replace("https://", "").replace("/", "")

    return host in parsed.netloc


def fetch_sitemap(url: str):
    """Try loading sitemap.xml."""
    try:
        r = requests.get(url, timeout=10)
        r.raise_for_status()

        soup = BeautifulSoup(r.content, "xml")
        urls = [normalize_url(loc.text) for loc in soup.find_all("loc")]

        if urls:
            logging.info(f"Sitemap loaded → {len(urls)} URLs")
        return urls

    except Exception as e:
        logging.warning(f"Sitemap fetch failed: {e}")
        return []


def fetch_page(url: str):
    """Static fetch, no JS execution."""
    try:
        r = requests.get(url, headers={"User-Agent": CRAWLER_USER_AGENT}, timeout=10)
        r.raise_for_status()
        return r.text, normalize_url(r.url)
    except Exception as e:
        logging.warning(f"Fetch failed [{url}] → {e}")
        return None, url


def extract_text_and_metadata(html: str, url: str):
    """Extract meaningful text + collect internal links."""
    soup = BeautifulSoup(html, "html.parser")

    title = soup.find("title").text.strip() if soup.find("title") else "No Title"

    main = soup.find("main") or soup.find("article") or soup.find("body") or soup
    texts = []

    for tag in main.find_all(["h1", "h2", "h3", "p", "li"]):
        txt = tag.get_text(" ", strip=True)
        if len(txt.split()) > 3:
            texts.append(txt)

    extracted = "\n".join(texts)

    # Find internal links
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


def chunk_text(text: str, metadata: dict):
    """Convert long extracted text into overlapping chunks."""
    words = text.split()
    chunks = []

    start = 0
    counter = 0

    while start < len(words):
        end = start + CHUNK_SIZE
        part = " ".join(words[start:end])

        chunk_id = (
            f"{metadata['path']}_{counter}_"
            f"{hashlib.sha1(part.encode()).hexdigest()[:6]}"
        )

        chunks.append({
            "id": chunk_id,
            "text": part,
            "url": metadata["url"],
            "canonical": metadata["canonical"],
            "title": metadata["title"],
            "path": metadata["path"],
            "headings": metadata["headings"]
        })

        counter += 1
        start += (CHUNK_SIZE - OVERLAP)

    return chunks


# ============================================================
# Crawler
# ============================================================

def crawl_all():
    logging.info("📡 Starting Leanext crawler...")

    urls = fetch_sitemap(SITEMAP_URL)
    if not urls:
        urls = [BASE_URL + p for p in URL_PATHS]

    urls = [normalize_url(u) for u in urls]

    queue = urls.copy()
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

        # Cache raw HTML
        try:
            os.makedirs(CRAWLER_CACHE_DIR, exist_ok=True)
            h = hashlib.sha256(final_url.encode()).hexdigest()
            with open(os.path.join(CRAWLER_CACHE_DIR, f"{h}.html"), "w") as f:
                f.write(html)
        except Exception:
            pass

        text, meta, links = extract_text_and_metadata(html, final_url)

        if text.strip():
            chunks = chunk_text(text, meta)
            all_chunks.extend(chunks)
            logging.info(f"Indexed {len(chunks)} chunks → {final_url}")

        for link in links:
            if link not in visited:
                queue.append(link)

        time.sleep(0.2)

    logging.info(f"✅ Total chunks collected: {len(all_chunks)}")
    return all_chunks


# ============================================================
# Build Main KB
# ============================================================

def build_main_kb():
    chunks = crawl_all()
    if not chunks:
        logging.error("❌ No chunks found. Aborting.")
        return

    os.makedirs(f"app/{CHROMA_DB_PATH}", exist_ok=True)

    logging.info("📦 Rebuilding MAIN Chroma collection...")
    client = chromadb.PersistentClient(path=f"app/{CHROMA_DB_PATH}")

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
        metadatas=[{
            "url": c["url"],
            "canonical": c["canonical"],
            "title": c["title"],
            "path": c["path"],
            "headings": json.dumps(c["headings"])
        } for c in chunks]
    )

    logging.info(f"✅ MAIN KB built → {col.count()} chunks.")


# ============================================================
# Build FAQ Suggestion Collection
# ============================================================

def build_faq_collection():
    logging.info("📦 Rebuilding FAQ suggestion index...")

    os.makedirs(f"app/{CHROMA_DB_PATH}", exist_ok=True)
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

    logging.info(f"✅ FAQ collection built → {col.count()} items.")


# ============================================================
# CLI
# ============================================================

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--build", action="store_true", help="Rebuild KB locally.")
    args = parser.parse_args()

    if args.build:
        build_main_kb()
        build_faq_collection()
        logging.info("🎉 All indexing completed.")


if __name__ == "__main__":
    main()
