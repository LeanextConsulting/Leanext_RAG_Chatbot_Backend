# app/main.py
"""
Leanext RAG FastAPI Backend

- Uses Day_19_B + Day_19_C for core RAG logic.
- Uses Day_19_F only as a helper for FAQ suggestions / pre-warming Chroma.
- NO import of Day_19_D (Streamlit), so Render will not require `streamlit`.
- Exposes:
    - GET  /               -> health check
    - POST /chat           -> main chat endpoint
    - OPTIONS /chat        -> preflight support for widget
    - GET  /debug/indexed  -> debug info
    - POST /feedback       -> widget feedback handler
    - POST /regenerate     -> stub
"""

from fastapi import FastAPI, Body, Response
from fastapi.middleware.cors import CORSMiddleware
import threading
import time
import logging

# ---- Core RAG entrypoints (high-level wrappers from Day_19_B) ----
from app.Day_19_B import get_kb_collection
from app.Day_19_C import answer_query_with_cache_first, regenerate_answer


# ---- FAQ helpers ----
from app.Day_19_F import load_faq_suggestions

# ---- Optional analytics / index helpers ----
from app.Day_19_E import get_index_stats, list_indexed_documents


# Logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# ----------------------------------------------------
# FastAPI + CORS (widget-friendly)
# ----------------------------------------------------
app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],          # Restrict later to your domain
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ----------------------------------------------------
# HEALTH CHECK
# ----------------------------------------------------
@app.get("/")
async def health():
    return {"status": "ok", "message": "Leanbot RAG backend running"}


# ----------------------------------------------------
# BACKGROUND INITIALIZATION
# ----------------------------------------------------
def background_startup():
    """
    Non-blocking startup:
    - Warm up Chroma client & main KB collection
    - Preload FAQ suggestions
    """
    time.sleep(1)
    logger.info("⏳ Background initialization started...")

    try:
        # 1) Warm up unified Chroma DB + main KB collection
        try:
            _ = get_kb_collection()
            logger.info("[Init] ChromaDB main KB collection loaded successfully.")
        except Exception as chroma_err:
            logger.warning(f"[Init] Chroma warm-up failed: {chroma_err}")

        # 2) Pre-warm FAQ suggestions
        try:
            num_faqs = len(load_faq_suggestions())
            logger.info(f"[Init] FAQ suggestions cached: {num_faqs} items.")
        except Exception as faq_err:
            logger.warning(f"[Init] FAQ suggestions failed: {faq_err}")

    except Exception as e:
        logger.error(f"[Init] Background init error: {e}")


# Run startup thread
threading.Thread(target=background_startup, daemon=True).start()


# ----------------------------------------------------
# CHAT ENDPOINT (Core RAG call)
# ----------------------------------------------------
@app.post("/chat")
async def chat(payload: dict = Body(...)):
    query = (payload.get("query") or "").strip()

    if not query:
        return {
            "response": "Please ask a question related to Leanext's services or solutions."
        }

    try:
        chroma_collection = get_kb_collection()

        (
            final_answer,
            source,
            distance,
            meta_list,
            is_unclear,
            cache_tuple,
            lang_code,
            lead_score,
        ) = answer_query_with_cache_first(
            query,
            chroma_collection,
            history_queries=""
        )

        return {
            "response": final_answer,
            "source": source,
            "distance": distance,
            "lead_score": lead_score,
        }

    except Exception as e:
        logger.exception(f"/chat error: {e}")
        return {
            "response": "Sorry, I'm having trouble answering that right now. Please try again in a moment."
        }


# ----------------------------------------------------
# OPTIONS /chat  (Fixes browser 405 preflight)
# ----------------------------------------------------
@app.options("/chat")
async def chat_options():
    return Response(status_code=200)


# ----------------------------------------------------
# DEBUG ENDPOINT  (/debug/indexed)
# ----------------------------------------------------
@app.get("/debug/indexed")
async def debug_indexed():
    """
    Safe debugging endpoint. Never crashes the server.
    """
    data = {
        "indexed_urls": [],
        "last_index_run": None,
        "total_chunks": None,
    }

    # Stats
    try:
        stats = get_index_stats()
        if isinstance(stats, dict):
            data.update(stats)
    except Exception as e:
        logger.warning(f"get_index_stats() failed: {e}")

    # URLs
    try:
        docs = list_indexed_documents(limit=50)
        urls = []
        if isinstance(docs, list):
            for d in docs:
                url = d.get("url") or d.get("canonical") or d.get("path")
                if url:
                    urls.append(url)
        data["indexed_urls"] = urls
    except Exception as e:
        logger.warning(f"list_indexed_documents() failed: {e}")

    return data


# ----------------------------------------------------
# FEEDBACK ENDPOINT
# ----------------------------------------------------
@app.post("/feedback")
async def collect_feedback(payload: dict = Body(...)):
    return {"status": "ok"}


# ----------------------------------------------------
# REGENERATE ENDPOINT (stub)
# ----------------------------------------------------
@app.post("/regenerate")
async def regenerate_answer(payload: dict = Body(...)):
    query = (payload.get("query") or "").strip()
    return {
        "answer": f"Regenerate endpoint working (stub). Last query: '{query}'",
        "metadata": {"regenerated": True},
    }
