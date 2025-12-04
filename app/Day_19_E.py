"""
Day_19_E.py
Cache Manager + ChromaDB Debug Utilities
-----------------------------------------

This module intentionally contains ONLY:
- cache read/write operations
- cache and DB initialization
- chroma index debugging tools

Analytics is now handled exclusively in FastAPI_Analytics.py.
"""

import sqlite3
import logging
from typing import Any, Dict, List
from difflib import get_close_matches

from app.Day_19_A import (
    CACHE_DB_PATH,
    CACHE_MATCH_THRESHOLD,
)

from app.Day_19_B import get_chroma_client


# -------------------------------------------------------------
# 1. CACHE INITIALIZATION
# -------------------------------------------------------------

def init_cache_db():
    """Initializes the SQLite cache DB."""
    try:
        conn = sqlite3.connect(CACHE_DB_PATH)
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS cache (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                query TEXT UNIQUE,
                answer TEXT,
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
# 2. CACHE OPERATIONS (Used by Day_19_C RAG engine)
# -------------------------------------------------------------

def get_cached_answer(query: str):
    """
    Retrieves a cached answer based on similarity matching.
    Returns (answer, source, matched_query) or None.
    """
    try:
        conn = sqlite3.connect(CACHE_DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT query, answer, source FROM cache")
        rows = cursor.fetchall()
        conn.close()

        if not rows:
            return None

        cached_queries = [row[0] for row in rows]
        match = get_close_matches(query, cached_queries, n=1, cutoff=CACHE_MATCH_THRESHOLD)

        if match:
            matched = match[0]
            conn = sqlite3.connect(CACHE_DB_PATH)
            cursor = conn.cursor()
            cursor.execute(
                "SELECT answer, source FROM cache WHERE query = ?",
                (matched,)
            )
            row = cursor.fetchone()
            conn.close()

            if row:
                logging.info(f"[Cache HIT] '{query[:20]}...' ≈ '{matched[:20]}...'")
                return row[0], row[1], matched

        logging.info(f"[Cache MISS] '{query[:20]}...'")
        return None

    except Exception as e:
        logging.error(f"[Cache] Retrieval failed: {e}")
        return None


def save_answer_to_cache(query: str, answer: str, source: str):
    """Saves a new answer to the cache."""
    try:
        conn = sqlite3.connect(CACHE_DB_PATH)
        cursor = conn.cursor()
        cursor.execute("""
            INSERT OR IGNORE INTO cache (query, answer, source)
            VALUES (?, ?, ?)
        """, (query, answer, source))
        conn.commit()
        conn.close()
        logging.info(f"[Cache] Saved '{query[:20]}...'")
    except Exception as e:
        logging.error(f"[Cache] Save failed: {e}")


def update_cached_answer(query: str, answer: str, source: str):
    """Updates an existing cached answer after regeneration."""
    try:
        conn = sqlite3.connect(CACHE_DB_PATH)
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE cache
            SET answer = ?, source = ?, created_at = CURRENT_TIMESTAMP
            WHERE query = ?
        """, (answer, source, query))
        conn.commit()
        conn.close()
        logging.info(f"[Cache] Updated '{query[:20]}...'")
        return True
    except Exception as e:
        logging.error(f"[Cache] Update failed: {e}")
        return False


# -------------------------------------------------------------
# 3. CHROMA INDEX DEBUG UTILITIES
# -------------------------------------------------------------

def _normalize(value):
    """Normalizes Chroma return formats."""
    if isinstance(value, list) and len(value) == 1 and isinstance(value[0], list):
        return value[0]
    return value or []


def get_index_stats() -> Dict[str, Any]:
    """Returns collection names + document counts."""
    client = get_chroma_client()
    collections = client.list_collections()

    out = []
    for col in collections:
        try:
            count = col.count()
        except:
            count = None

        out.append({
            "name": col.name,
            "count": count
        })

    return {
        "total_collections": len(collections),
        "collections": out
    }


def list_indexed_documents(collection_name: str | None = None, limit: int = 100):
    """Lists indexed documents + metadata."""
    client = get_chroma_client()

    if collection_name:
        try:
            cols = [client.get_collection(name=collection_name)]
        except:
            return []
    else:
        cols = client.list_collections()

    results = []

    for col in cols:
        try:
            data = col.get(include=["documents", "metadatas", "ids"])
        except:
            continue

        ids = _normalize(data.get("ids"))
        docs = _normalize(data.get("documents"))
        metas = _normalize(data.get("metadatas"))

        for i, d, m in zip(ids, docs, metas):
            results.append({
                "collection": col.name,
                "id": i,
                "document": d,
                "metadata": m
            })

            if len(results) >= limit:
                return results

    return results
