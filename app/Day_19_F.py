"""
Day_19_F.py
FAQ Suggestion Helper (Railway-Safe Version)
--------------------------------------------

Safe behaviors:
- Never re-embeds FAQ questions
- Never recreates folders on Railway ephemeral FS
- Loads FAQ collection only if prebuilt
- Always returns stable structures
"""

# v4 - forced rebuild

import logging
from typing import Any, Dict, List, Optional, Union, Protocol

from app.Day_19_A import FAQ_COLLECTION_NAME
from app.Day_19_B import get_chroma_client


# ---------------------------
# Protocol for type checking
# ---------------------------
class Collection(Protocol):
    name: str
    def get(self, ds=None, where=None, include=None) -> Dict[str, Any]: ...
    def query(
        self,
        query_texts: List[str],
        n_results: int,
        include: List[str]
    ) -> Dict[str, Any]: ...


# ---------------------------
# Module-Level Caches
# ---------------------------
_faq_collection: Optional[Collection] = None
_cached_faq_docs: Optional[List[Dict[str, Any]]] = None


# ---------------------------------------------------------
# 1. Load or create Lightweight FAQ Collection
# ---------------------------------------------------------
def get_faq_collection() -> Collection:
    """
    Ensures:
    - No embedding function is attached (prevents re-embedding on load)
    - Never creates additional directories on Railway
    """
    global _faq_collection

    if _faq_collection is not None:
        return _faq_collection

    client = get_chroma_client()

    # Try finding prebuilt FAQ collection
    try:
        for col in client.list_collections():
            if col.name.lower() == FAQ_COLLECTION_NAME.lower():
                logging.info(f"[FAQ] Using existing FAQ collection: {col.name}")
                _faq_collection = col
                return _faq_collection
    except Exception as e:
        logging.warning(f"[FAQ] list_collections() failed: {e}")

    # Fallback: Create empty FAQ collection
    logging.info(f"[FAQ] Creating empty FAQ collection: {FAQ_COLLECTION_NAME}")

    try:
        _faq_collection = client.get_or_create_collection(
            name=FAQ_COLLECTION_NAME,
            metadata={"description": "Leanext FAQ Suggestions (vector search)"},
            # No embedding function attached → prevents re-embedding
        )
    except Exception as e:
        logging.error(f"[FAQ] Failed to create FAQ collection: {e}")
        raise

    return _faq_collection


# ---------------------------------------------------------
# 2. Load and Normalize FAQ Items
# ---------------------------------------------------------
def load_faq_suggestions(max_items: int = 100) -> List[Dict[str, Any]]:
    global _cached_faq_docs

    faq_col = get_faq_collection()

    try:
        data = faq_col.get(include=["documents", "metadatas"])
        ids = data.get("ids") or []

    except Exception as e:
        logging.error(f"[FAQ] .get() failed: {e}")
        _cached_faq_docs = []
        return []

    def normalize(value: Union[List, List[List]]):
        if isinstance(value, list) and len(value) == 1 and isinstance(value[0], list):
            return value[0]
        return value or []

    ids = data.get("ids", [])
    docs = normalize(data.get("documents", [])) or []
    metas = normalize(data.get("metadatas", [])) or []


    result = []
    for _id, doc, meta in zip(ids, docs, metas):
        if not doc:
            continue

        result.append({
            "id": _id,
            "question": doc.strip(),
            "metadata": meta or {}
        })

    _cached_faq_docs = result[:max_items]
    logging.info(f"[FAQ] Cached {len(_cached_faq_docs)} FAQ items.")
    return _cached_faq_docs


# ---------------------------------------------------------
# 3. Query Similar FAQ Entries (Railway-Safe)
# ---------------------------------------------------------
def get_similar_faqs(query: str, top_k: int = 5) -> List[Dict[str, Any]]:
    global _cached_faq_docs

    faq_col = get_faq_collection()

    # If blank query → fallback to cached FAQs
    if not query or not query.strip():
        if _cached_faq_docs is None:
            load_faq_suggestions()
        return (_cached_faq_docs or [])[:top_k]

    try:
        res = faq_col.query(
            query_texts=[query],
            n_results=top_k,
            include=["documents", "metadatas", "distances"]
        )
    except Exception as e:
        logging.warning(f"[FAQ] Query failure: {e}")
        if _cached_faq_docs is None:
            load_faq_suggestions()
        return (_cached_faq_docs or [])[:top_k]

    def unwrap(value):
        if isinstance(value, list) and len(value) == 1 and isinstance(value[0], list):
            return value[0]
        return value

    ids = unwrap(res.get("ids", []))
    docs = unwrap(res.get("documents", []))
    metas = unwrap(res.get("metadatas", []))
    dists = unwrap(res.get("distances", []))

    out = []
    for _id, doc, meta, dist in zip(ids, docs, metas, dists):
        if not doc:
            continue
        out.append({
            "id": _id,
            "question": doc,
            "score": float(dist) if dist is not None else None,
            "metadata": meta or {}
        })

    # If Chroma returned usable results
    if out:
        return out

    # Otherwise fallback
    if _cached_faq_docs is None:
        load_faq_suggestions()

    return (_cached_faq_docs or [])[:top_k]
