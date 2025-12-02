"""
Day_19_F.py
FAQ Suggestion Helper Module (Production-Safe)
----------------------------------------------
This version is aligned with:
- Day_19_A (FAQ_COLLECTION_NAME)
- Day_19_B (unified persistent Chroma client)
- Day_19_C (RAG engine)
- Render deployment constraints

Key goals:
- Never embed or rebuild embeddings
- Never create conflicting DB directories
- Load FAQ entries safely
- Return consistent output formats
- Auto-create FAQ collection if missing (empty)
"""

from typing import Any, Dict, List, Optional, Union
from typing import Protocol
from app.Day_19_A import FAQ_COLLECTION_NAME

# Unified Chroma client
from app.Day_19_B import get_chroma_client


# ---- Protocol for type hinting (avoids IDE warnings) ----
class Collection(Protocol):
    name: str
    def get(self, include: List[str]) -> Dict[str, Any]: ...
    def query(self, query_texts: List[str], n_results: int, include: List[str]) -> Dict[str, Any]: ...


# Internal caches
_faq_collection: Optional[Collection] = None
_cached_faq_docs: Optional[List[Dict[str, Any]]] = None


# ---------------------------------------------------------
# 1. Fetch or create the FAQ collection
# ---------------------------------------------------------

def get_faq_collection() -> Collection:
    """
    Returns the FAQ collection, guarantees:
    - Uses unified Chroma client
    - Creates FAQ collection if missing
    - Never triggers re-embedding
    """
    global _faq_collection

    if _faq_collection is None:
        client = get_chroma_client()
        all_cols = client.list_collections()

        # Try finding an existing FAQ collection
        for col in all_cols:
            if col.name.lower() == FAQ_COLLECTION_NAME.lower():
                print(f"[Day_19_F] Using existing FAQ collection: {col.name}")
                _faq_collection = col
                return _faq_collection

        # If not found → create empty FAQ collection (safe)
        print(f"[Day_19_F] Creating FAQ collection: {FAQ_COLLECTION_NAME}")
        _faq_collection = client.get_or_create_collection(
            name=FAQ_COLLECTION_NAME,
            metadata={"description": "Leanext FAQ Suggestions"}
        )

    return _faq_collection


# ---------------------------------------------------------
# 2. Load & normalize all FAQ items
# ---------------------------------------------------------

def load_faq_suggestions(max_items: int = 100) -> List[Dict[str, Any]]:
    """
    Loads and caches FAQ items.
    Supports both:
        - New-style: get() returns lists
        - Old-style: nested lists
    """
    global _cached_faq_docs

    faq_col = get_faq_collection()
    data = faq_col.get(include=["documents", "metadatas", "ids"])

    # Normalize formats
    def normalize(value: Union[List, List[List]]):
        if isinstance(value, list) and len(value) == 1 and isinstance(value[0], list):
            return value[0]  # unwrap [["a","b"]] → ["a","b"]
        return value

    ids = normalize(data.get("ids", [])) or []
    docs = normalize(data.get("documents", [])) or []
    metas = normalize(data.get("metadatas", [])) or []

    faq_items = []
    for _id, doc, meta in zip(ids, docs, metas):
        if not doc:
            continue
        faq_items.append({
            "id": _id,
            "question": doc.strip(),
            "metadata": meta or {}
        })

    _cached_faq_docs = faq_items[:max_items]
    print(f"[Day_19_F] Cached {len(_cached_faq_docs)} FAQ items.")
    return _cached_faq_docs


# ---------------------------------------------------------
# 3. Query similar FAQ entries with fallback logic
# ---------------------------------------------------------
# ---------------------------------------------------------
# 3. Query similar FAQ entries with safe fallback logic
# ---------------------------------------------------------

def get_similar_faqs(query: str, top_k: int = 5) -> List[Dict[str, Any]]:
    """
    Safe FAQ suggestion engine.
    - No metadata filters (avoids 'collections.topic' errors)
    - Works purely on document embeddings
    - Falls back to cached FAQ items
    """
    faq_col = get_faq_collection()

    # Empty query → return cached basics
    if not query.strip():
        global _cached_faq_docs
        if _cached_faq_docs is None:
            load_faq_suggestions()
        return (_cached_faq_docs or [])[:top_k]

    try:
        # Pure vector similarity search
        res = faq_col.query(
            query_texts=[query],
            n_results=top_k,
            include=["documents", "metadatas", "distances", "ids"]
        )

        def unwrap(v):
            if isinstance(v, list) and len(v) == 1 and isinstance(v[0], list):
                return v[0]
            return v

        ids = unwrap(res.get("ids", []))
        docs = unwrap(res.get("documents", []))
        metas = unwrap(res.get("metadatas", []))
        dists = unwrap(res.get("distances", []))

        output = []
        for _id, doc, meta, dist in zip(ids, docs, metas, dists):
            if not doc:
                continue
            output.append({
                "id": _id,
                "question": doc.strip(),
                "score": float(dist) if dist is not None else None,
                "metadata": meta or {}
            })

        if output:
            return output

    except Exception as e:
        print(f"[Day_19_F] FAQ query error (safe fallback): {e}")

    # Fallback: use cached FAQ list
    global _cached_faq_docs
    if _cached_faq_docs is None:
        load_faq_suggestions()
    return (_cached_faq_docs or [])[:top_k]
