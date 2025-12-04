"""
app/Day_19_B.py

Production-ready ChromaDB utilities.

- Uses a single unified persist directory at the repository root: ./chroma_db
- Exposes a singleton Chroma client via get_chroma_client()
- Exposes get_kb_collection() which returns a usable collection handle.
- Provides search_leanext_kb(...) and search_leanext_kb_formatted(...) helpers.

Notes:
- This module will create the persist dir if missing.
- If the DB is empty (no collections), it will create a named collection
  ('leanext_kb') so the rest of the app can still operate without throwing.
- Telemetry for Chroma is disabled to prevent noisy logs / telemetry errors.
"""

from __future__ import annotations
import os
import logging
from typing import Any, Dict, List, Optional

import chromadb
from chromadb import PersistentClient

# Optional import for typing; chromadb's Collection model location may vary by version.
from typing import Protocol, Any, Dict, List

class Collection(Protocol):
    name: str
    def query(
        self,
        query_texts: List[str],
        n_results: int,
        where: Dict[str, Any],
        include: List[str],
    ) -> Dict[str, Any]:
        ...

# -----------------------------
logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

# -----------------------------
# Unified Chroma DB path
# -----------------------------
# Store Chroma DB at repository root: ./chroma_db
# Use the committed prebuilt Chroma DB under app/chroma_db_leanext
CHROMA_PERSIST_DIRECTORY = os.path.join(os.path.dirname(__file__), "chroma_db_leanext")

# Fail fast in production if the prebuilt DB folder is missing.
# This prevents silently creating an empty DB and forces you to notice missing commit.
if not os.path.exists(CHROMA_PERSIST_DIRECTORY):
    raise RuntimeError(f"Chroma DB directory missing: {CHROMA_PERSIST_DIRECTORY}")

# -----------------------------
# Disable Chroma telemetry (quiet noisy errors)
# -----------------------------
# This is a defensive monkeypatch that avoids telemetry capture errors.
try:
    chromadb.api.telemetry.events.ClientStartEvent.capture = lambda *args, **kwargs: None  # type: ignore
except Exception:
    # Best-effort: if the attribute isn't present, ignore.
    pass

# -----------------------------
# Singleton client + collection
# -----------------------------
_client: Optional[PersistentClient] = None
_kb_collection: Optional[Collection] = None

# Preferred collection names (heuristic)
_PREFERRED_COLLECTION_NAMES = ["leanext_kb", "leanext_main", "leanext_docs", "default_kb", "kb"]


def get_chroma_client() -> PersistentClient:
    """
    Return a singleton PersistentClient pointing to CHROMA_PERSIST_DIRECTORY.
    Creates the directory if missing (already done above).
    """
    global _client

    if _client is None:
        try:
            _client = PersistentClient(path=CHROMA_PERSIST_DIRECTORY)
            logger.info(f"[Day_19_B] Connected to Chroma at: {CHROMA_PERSIST_DIRECTORY}")
        except Exception as e:
            logger.error(f"[Day_19_B] Failed to instantiate PersistentClient: {e}")
            # Re-raise — caller should handle this. In practice this rarely fails if directory exists.
            raise

    return _client


def _normalize_col_name(col: Any) -> str:
    """
    Safely extract a collection's name whether the item is an object or a dict.
    """
    if not col:
        return ""
    if isinstance(col, dict):
        return col.get("name", "") or col.get("id", "") or ""
    # Object with attribute .name
    return getattr(col, "name", "") or getattr(col, "id", "")


def _pick_kb_collection(client: PersistentClient) -> Collection:
    """
    Pick a sensible 'main' KB collection. Preference order:
      - Exact matches in _PREFERRED_COLLECTION_NAMES
      - Otherwise use the first collection
      - If no collections exist, create 'leanext_kb' and return it
    This function returns a collection object (the actual object returned by chromadb).
    """
    try:
        collections = client.list_collections() or []
    except Exception as e:
        logger.error(f"[Day_19_B] client.list_collections() failed: {e}")
        collections = []

    # Extract names and objects
    name_to_col = []
    for col in collections:
        name = _normalize_col_name(col)
        name_to_col.append((name, col))

    # Try preferred names
    for pref in _PREFERRED_COLLECTION_NAMES:
        for name, col in name_to_col:
            if name == pref:
                logger.info(f"[Day_19_B] Using preferred KB collection: {name}")
                return col

    # Fallback: first collection if available
    if name_to_col:
        first_name, first_col = name_to_col[0]
        logger.info(f"[Day_19_B] Using fallback KB collection: {first_name}")
        return first_col

    # No collections: create a default one
    try:
        logger.info("[Day_19_B] No collections found — creating default collection 'leanext_kb'")
        collection = client.create_collection("leanext_kb")
        return collection
    except Exception as e:
        logger.error(f"[Day_19_B] Failed to create default collection: {e}")
        raise RuntimeError("ChromaDB has no collections and default collection creation failed.") from e


def get_kb_collection() -> Collection:
    """
    Return a singleton handle to the 'main' KB collection.
    This will attempt to pick a sensible existing collection or create a default.
    """
    global _kb_collection

    if _kb_collection is None:
        client = get_chroma_client()
        _kb_collection = _pick_kb_collection(client)

    return _kb_collection


# -------------------------------------------------------------------
# Public search helpers
# -------------------------------------------------------------------
def search_leanext_kb(
    query: str,
    n_results: int = 5,
    where: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Low-level wrapper around Chroma's .query().

    Returns the raw Chroma response structure:
      {
        "ids": [[...]],
        "distances": [[...]],
        "documents": [[...]],
        "metadatas": [[...]],
      }

    If the collection is not available, returns an empty-structured response.
    """
    if not query or not query.strip():
        return {"ids": [[]], "documents": [[]], "metadatas": [[]], "distances": [[]]}

    try:
        collection = get_kb_collection()
    except Exception as e:
        logger.error(f"[Day_19_B] Unable to get KB collection for query '{query}': {e}")
        return {"ids": [[]], "documents": [[]], "metadatas": [[]], "distances": [[]]}

    try:
        result = collection.query(
            query_texts=[query],
            n_results=n_results,
            where=where or {},
            include=["documents", "metadatas", "distances"],
        )
        return result
    except Exception as e:
        logger.error(f"[Day_19_B] Chroma query failed: {e}")
        return {"ids": [[]], "documents": [[]], "metadatas": [[]], "distances": [[]]}


def search_leanext_kb_formatted(
    query: str,
    n_results: int = 5,
    where: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """
    Convenience wrapper that returns a cleaner list of dicts:

    [
      {
        "id": "...",
        "score": <float>,
        "document": "...",
        "metadata": {...},
      },
      ...
    ]
    """
    raw = search_leanext_kb(query=query, n_results=n_results, where=where)

    ids = raw.get("ids", [[]])[0] or []
    docs = raw.get("documents", [[]])[0] or []
    metas = raw.get("metadatas", [[]])[0] or []
    dists = raw.get("distances", [[]])[0] or []

    formatted: List[Dict[str, Any]] = []
    for _id, doc, meta, dist in zip(ids, docs, metas, dists):
        formatted.append(
            {
                "id": _id,
                "score": float(dist) if dist is not None else None,
                "document": doc,
                "metadata": meta or {},
            }
        )

    return formatted
