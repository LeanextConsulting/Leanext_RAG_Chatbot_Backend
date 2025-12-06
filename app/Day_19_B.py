"""
Day_19_B.py
Production-ready ChromaDB utilities.

- Uses unified DB directory from Day_19_A (Railway-safe)
- Never crashes if folder missing (Railway ephemeral FS handling)
- Exposes:
    get_chroma_client()
    get_kb_collection()
    search_leanext_kb()
    search_leanext_kb_formatted()

- Telemetry disabled (solves Chroma noise/warnings)
"""

from __future__ import annotations
import os
import shutil
import logging
from typing import Any, Dict, List, Optional, Protocol

import chromadb
from chromadb import PersistentClient

# Load CHROMA_DB_PATH from Day_19_A
from app.Day_19_A import CHROMA_DB_PATH


# -----------------------------
# Logging
# -----------------------------
logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


# -----------------------------
# Protocol for type checking
# -----------------------------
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
# Chroma DB Path (Unified)
# -----------------------------
CHROMA_PERSIST_DIRECTORY = CHROMA_DB_PATH
# -----------------------------
# FORCE WIPE OLD INCOMPATIBLE CHROMA DB (ONE-TIME SAFETY)
# -----------------------------
if os.path.exists(CHROMA_PERSIST_DIRECTORY):
    try:
        shutil.rmtree(CHROMA_PERSIST_DIRECTORY)
        logger.warning("⚠️ Forced Chroma DB wipe due to schema mismatch")
        os.makedirs(CHROMA_PERSIST_DIRECTORY, exist_ok=True)
    except Exception as e:
        logger.error(f"[Day_19_B] Failed to wipe old Chroma DB: {e}")


# Ensure directory exists (Railway may mount /mnt/data empty)
try:
    os.makedirs(CHROMA_PERSIST_DIRECTORY, exist_ok=True)
except Exception as e:
    logger.warning(f"[Day_19_B] Could not create persist directory: {e}")


# -----------------------------
# Disable Chroma Telemetry
# -----------------------------
try:
    chromadb.api.telemetry.events.ClientStartEvent.capture = (
        lambda *args, **kwargs: None
    )  # type: ignore
except Exception:
    pass


# -----------------------------
# Singleton Instances
# -----------------------------
_client: Optional[PersistentClient] = None
_kb_collection: Optional[Collection] = None

# Preferred naming for collections
_PREFERRED_COLLECTION_NAMES = [
    "leanext_kb",
    "leanext_main",
    "leanext_docs",
    "default_kb",
    "kb",
]


# -------------------------------------------------
# Client
# -------------------------------------------------
import os
os.environ["ANONYMIZED_TELEMETRY"] = "False"

def get_chroma_client() -> PersistentClient:
    """
    Returns a singleton Chroma PersistentClient.
    Ensures directory exists. Never crashes on startup.
    """
    global _client

    if _client is None:
        try:
            _client = PersistentClient(path=CHROMA_PERSIST_DIRECTORY)
            logger.info(f"[Day_19_B] Connected to Chroma at: {CHROMA_PERSIST_DIRECTORY}")
        except Exception as e:
            logger.error(f"[Day_19_B] Failed to create PersistentClient: {e}")
            raise

    return _client


# -------------------------------------------------
# Internal helpers
# -------------------------------------------------
def _normalize_col_name(col: Any) -> str:
    """Safely pull out .name or .id."""
    if isinstance(col, dict):
        return col.get("name") or col.get("id") or ""

    return getattr(col, "name", "") or getattr(col, "id", "")


def _pick_kb_collection(client: PersistentClient) -> Collection:
    """Heuristically pick the correct KB collection."""

    try:
        collections = client.list_collections()
    except Exception as e:
        logger.error(f"[Day_19_B] list_collections() failed: {e}")
        collections = []

    name_to_col = [( _normalize_col_name(col), col ) for col in collections]

    # 1. Try preferred names
    for pref in _PREFERRED_COLLECTION_NAMES:
        for name, col in name_to_col:
            if name == pref:
                logger.info(f"[Day_19_B] Using preferred KB collection: {name}")
                return col

    # 2. Fallback: first collection
    if name_to_col:
        name, col = name_to_col[0]
        logger.info(f"[Day_19_B] Using fallback KB collection: {name}")
        return col

    # 3. If no collections → create empty default
    logger.warning("[Day_19_B] No collections found — creating 'leanext_kb'")
    try:
        return client.get_or_create_collection("leanext_kb")
    except Exception as e:
        logger.error(f"[Day_19_B] Failed to create default collection: {e}")
        raise


# -------------------------------------------------
# Public: get KB collection
# -------------------------------------------------
def get_kb_collection() -> Collection:
    """
    Returns a singleton KB collection.
    Safe to call anytime. Auto-creates empty collection if missing.
    """
    global _kb_collection

    if _kb_collection is None:
        client = get_chroma_client()
        _kb_collection = _pick_kb_collection(client)

    return _kb_collection


# -------------------------------------------------
# Public Search APIs
# -------------------------------------------------
def search_leanext_kb(
    query: str,
    n_results: int = 5,
    where: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Raw Chroma search wrapper.
    Always returns a valid response dict (never crashes).
    """

    if not query or not query.strip():
        return {"ids": [[]], "documents": [[]], "metadatas": [[]], "distances": [[]]}

    try:
        collection = get_kb_collection()
    except Exception as e:
        logger.error(f"[Day_19_B] Failed to load KB collection: {e}")
        return {"ids": [[]], "documents": [[]], "metadatas": [[]], "distances": [[]]}

    try:
        return collection.query(
            query_texts=[query],
            n_results=n_results,
            where=where or {},
            include=["documents", "metadatas", "distances"],
        )
    except Exception as e:
        logger.error(f"[Day_19_B] Chroma query error: {e}")
        return {"ids": [[]], "documents": [[]], "metadatas": [[]], "distances": [[]]}


def search_leanext_kb_formatted(
    query: str,
    n_results: int = 5,
    where: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """
    Cleaner format wrapper:
    [
        { id, score, document, metadata }
    ]
    """

    raw = search_leanext_kb(query, n_results, where)

    ids = (raw.get("ids") or [[]])[0] or []
    docs = (raw.get("documents") or [[]])[0] or []
    metas = (raw.get("metadatas") or [[]])[0] or []
    dists = (raw.get("distances") or [[]])[0] or []

    out = []
    for _id, doc, meta, dist in zip(ids, docs, metas, dists):
        out.append(
            {
                "id": _id,
                "score": float(dist) if dist is not None else None,
                "document": doc,
                "metadata": meta or {},
            }
        )

    return out
