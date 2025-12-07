"""
Day_19_E.py
Cache Manager + ChromaDB Debug Utilities
-----------------------------------------

Safely handles:
- Cache read/write
- DB initialization
- Chroma debugging

Fully Railway-safe: WAL mode, thread-safe SQLite, no heavy operations.
"""

import sqlite3
import logging
import threading
import os
from typing import Any, Dict, List
from difflib import get_close_matches

from app.Day_19_A import CACHE_DB_PATH, CACHE_MATCH_THRESHOLD
from app.Day_19_B import get_chroma_client   # <-- FIXED: missing import

# Thread-safe DB operations
_db_lock = threading.Lock()


# -------------------------------------------------------------
# 1. CACHE INITIALIZATION
# -------------------------------------------------------------
def init_cache_db():
    try:
        os.makedirs(os.path.dirname(CACHE_DB_PATH), exist_ok=True)

        conn = sqlite3.connect(CACHE_DB_PATH, check_same_thread=False)
        cur = conn.cursor()

        cur.execute("PRAGMA journal_mode=WAL;")
        cur.execute("""
            CREATE TABLE IF NOT EXISTS cache (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                query TEXT UNIQUE,
                answer TEXT,
                tag TEXT,
                source TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)

        conn.commit()
        conn.close()
        logging.info(f"[Cache] Initialized at {CACHE_DB_PATH}")

    except Exception as e:
        logging.error(f"[Cache] Initialization failed: {e}")


# -------------------------------------------------------------
# 2. CACHE READ / WRITE
# -------------------------------------------------------------
def get_cached_answer(query: str):
    """
    Returns: (answer, tag, matched_query)
    or None if no match.
    """
    try:
        with _db_lock:
            conn = sqlite3.connect(CACHE_DB_PATH, check_same_thread=False)
            cur = conn.cursor()
            cur.execute("SELECT query, answer, tag FROM cache")
            rows = cur.fetchall()
            conn.close()

        if not rows:
            return None

        all_queries = [row[0] for row in rows]
        match = get_close_matches(query, all_queries, n=1, cutoff=CACHE_MATCH_THRESHOLD)

        if match:
            matched = match[0]

            with _db_lock:
                conn = sqlite3.connect(CACHE_DB_PATH, check_same_thread=False)
                cur = conn.cursor()
                cur.execute("SELECT answer, tag FROM cache WHERE query = ?", (matched,))
                row = cur.fetchone()
                conn.close()

            if row:
                logging.info(f"[Cache HIT] '{query[:20]}…' ≈ '{matched[:20]}…'")
                return row[0], row[1], matched

        logging.info(f"[Cache MISS] '{query[:20]}…'")
        return None

    except Exception as e:
        logging.error(f"[Cache] Retrieval failed: {e}")
        return None


def save_answer_to_cache(query: str, answer: str, tag: str):
    try:
        with _db_lock:
            conn = sqlite3.connect(CACHE_DB_PATH, check_same_thread=False)
            cur = conn.cursor()

            cur.execute(
                "INSERT OR IGNORE INTO cache (query, answer, tag) VALUES (?, ?, ?)",
                (query, answer, tag)
            )

            conn.commit()
            conn.close()

        logging.info(f"[Cache] Saved '{query[:20]}…'")

    except Exception as e:
        logging.error(f"[Cache] Save failed: {e}")


def update_cached_answer(query: str, answer: str, source: str):
    """Updates existing cache entry after regeneration."""
    try:
        conn = sqlite3.connect(CACHE_DB_PATH, check_same_thread=False)
        cur = conn.cursor()

        cur.execute("""
            UPDATE cache
            SET answer = ?, source = ?, created_at = CURRENT_TIMESTAMP
            WHERE query = ?
        """, (answer, source, query))

        conn.commit()
        conn.close()

        logging.info(f"[Cache] Updated '{query[:20]}…'")
        return True

    except Exception as e:
        logging.error(f"[Cache] Update failed: {e}")
        return False


# -------------------------------------------------------------
# 3. CHROMA DEBUG UTILITIES
# -------------------------------------------------------------
def _normalize(value):
    if isinstance(value, list) and len(value) == 1 and isinstance(value[0], list):
        return value[0]
    return value or []


def get_index_stats() -> Dict[str, Any]:
    """Returns available Chroma collections + document counts."""
    client = get_chroma_client()
    collections = client.list_collections()

    out = []
    for col in collections:
        try:
            count = col.count()
        except Exception:
            count = None

        out.append({"name": col.name, "count": count})

    return {"total_collections": len(collections), "collections": out}

from typing import Optional

def list_indexed_documents(collection_name: Optional[str] = None, limit: int = 100):
    """
    Returns a trimmed list of indexed Chroma documents with metadata.
    """
    client = get_chroma_client()

    try:
        if collection_name:
            cols = [client.get_collection(collection_name)]
        else:
            cols = client.list_collections()
    except Exception:
        return []

    results = []

    for col in cols:
        try:
            data = col.get(include=["documents", "metadatas", "ids"])
        except Exception:
            continue

        ids = _normalize(data.get("ids"))
        docs = _normalize(data.get("documents"))
        metas = _normalize(data.get("metadatas"))

        for _id, doc, meta in zip(ids, docs, metas):
            results.append({
                "collection": col.name,
                "id": _id,
                "document": doc,
                "metadata": meta,
            })

            if len(results) >= limit:
                return results

    return results
