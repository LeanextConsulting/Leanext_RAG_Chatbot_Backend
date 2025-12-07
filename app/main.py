# app/main.py
"""
Leanext RAG FastAPI Backend — Railway Optimized
"""

from fastapi import FastAPI, Body, Response
from fastapi.middleware.cors import CORSMiddleware
import threading
import time
import logging

# -------- Core RAG Engine --------
from app.Day_19_B import get_kb_collection
from app.Day_19_C import answer_query_with_cache_first, regenerate_answer

# -------- FAQ Helpers --------
from app.Day_19_F import load_faq_suggestions

# -------- Cache + Debug Tools --------
from app.Day_19_E import init_cache_db, get_index_stats, list_indexed_documents

# -------- Analytics (Railway Safe) --------
from app.FastAPI_Analytics import log_interaction, log_lead_event

# -------- Demo Scheduler --------
from app.demo_scheduler import save_demo_submission


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

import os
from pathlib import Path

import os

print("🚨 RAILWAY GROQ KEY =", os.getenv("GROQ_API_KEY"))

# --- TEMP: One-time Railway cache reset ---
CACHE_DB_PATH = Path("/mnt/data/chat_cache.db")

if CACHE_DB_PATH.exists():
    try:
        for suffix in ["", "-wal", "-shm"]:
            p = Path(str(CACHE_DB_PATH) + suffix)
            if p.exists():
                p.unlink()
        print("✅ Railway cache reset completed")
    except Exception as e:
        print("⚠️ Railway cache reset failed:", e)


# ----------------------------------------------------------
# FASTAPI + CORS
# ----------------------------------------------------------
app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],            # Widget requires public CORS
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ----------------------------------------------------------
# HEALTH CHECK
# ----------------------------------------------------------
@app.get("/")
async def health():
    return {"status": "ok", "message": "Leanbot RAG backend running"}


# ----------------------------------------------------------
# BACKGROUND STARTUP WORKER
# ----------------------------------------------------------
def background_startup():
    """
    Warm up:
    - Cache DB
    - Analytics DB (auto initializes)
    - Load FAQ
    - Warm ChromaDB collection
    """

    time.sleep(1)
    logger.info("⏳ Background initialization beginning...")

    # 1) Initialize Cache Database
    try:
        init_cache_db()
        logger.info("[Init] Cache DB ready.")
    except Exception as e:
        logger.warning(f"[Init] Cache DB failed: {e}")

    # 2) Warm Knowledge Base Collection
    try:
        _ = get_kb_collection()
        logger.info("[Init] Chroma main collection loaded.")
    except Exception as e:
        logger.warning(f"[Init] Chroma warm-up failed: {e}")

    # 3) Preload FAQ suggestions
    try:
        count = len(load_faq_suggestions())
        logger.info(f"[Init] FAQ suggestions cached: {count}")
    except Exception as e:
        logger.warning(f"[Init] FAQ load failed: {e}")

    logger.info("✅ Background initialization finished.")


threading.Thread(target=background_startup, daemon=True).start()


# ----------------------------------------------------------
# /chat — Main Chat Endpoint (Widget Calls This)
# ----------------------------------------------------------
@app.post("/chat")
async def chat(payload: dict = Body(...)):
    query = (payload.get("query") or "").strip()

    if not query:
        return {"response": "Please enter a valid question."}

    try:
        collection = get_kb_collection()

        (
            final_answer,
            source,
            distance,
            meta_list,
            related_page,
            is_unclear,
            cache_tuple,
            lang_code,
            lead_score,
        ) = answer_query_with_cache_first(query, collection, history_queries="")

        # Log analytics
        log_interaction({
            "user_query": query,
            "bot_response": final_answer,
            "source": source,
            "lead_score": lead_score,
            "language": lang_code
        })

        log_lead_event(
            query=query,
            score=lead_score,
            contact_requested=False,
            rag_distance=distance,
            turns=1
        )

        return {
            "response": final_answer,
            "source": source,
            "distance": distance,
            "lead_score": lead_score,
            "detected_lang": lang_code,
            "related_page": related_page
        }

    except Exception as e:
        logger.exception(f"/chat error: {e}")
        return {
            "response": "Sorry, something went wrong.",
            "source": "error",
            "distance": None,
            "lead_score": 0.0,
            "detected_lang": "en"
        }


# Preflight OPTIONS route
@app.options("/chat")
async def chat_options():
    return Response(status_code=200)


# ----------------------------------------------------------
# /regenerate — Widget’s “Try Again” Button
# ----------------------------------------------------------
@app.post("/regenerate")
async def regen(payload: dict = Body(...)):
    query = (payload.get("query") or "").strip()
    collection = get_kb_collection()

    (
        final_answer,
        source,
        distance,
        meta_list,
        related_page,
        is_unclear,
        cache_tuple,
        lang_code,
        lead_score,
    ) = regenerate_answer(query, collection, history_queries="")

    return {
        "response": final_answer,
        "source": source,
        "distance": distance,
        "lead_score": lead_score,
        "metadata": meta_list,
        "detected_lang": lang_code,
        "related_page": related_page
    }


# ----------------------------------------------------------
# /schedule-demo — Lead Form Submission
# ----------------------------------------------------------
@app.post("/schedule-demo")
async def schedule_demo(payload: dict = Body(...)):
    name = (payload.get("name") or "").strip()
    email = (payload.get("email") or "").strip()
    demo_type = (payload.get("demo_type") or "").strip()

    if not all([name, email, demo_type]):
        return {"success": False, "message": "Missing required fields."}

    ok = save_demo_submission(name, email, demo_type)

    return {
        "success": ok,
        "message": "Saved successfully." if ok else "Failed to save."
    }


# ----------------------------------------------------------
# /lead — Widget Lead Modal (High Intent)
# ----------------------------------------------------------
@app.post("/lead")
async def save_lead(payload: dict = Body(...)):
    name = payload.get("name", "Anonymous")

    log_lead_event(
        query=f"Lead: {name}",
        score=5.0,
        contact_requested=True,
        rag_distance=None,
        turns=None
    )

    return {"status": "ok", "message": "Lead saved"}


# ----------------------------------------------------------
# DEBUG ENDPOINT — Widget Debug Panel
# ----------------------------------------------------------
@app.get("/debug/indexed")
async def debug_indexed():
    out = {"indexed_urls": [], "collections": [], "total_collections": 0}

    try:
        stats = get_index_stats()
        out.update(stats)
    except Exception as e:
        logger.warning(f"Debug stats failed: {e}")

    try:
        docs = list_indexed_documents(limit=50)
        urls = []

        for d in docs:
            url = (
                d["metadata"].get("url")
                or d["metadata"].get("canonical")
                or d["metadata"].get("path")
            )
            if url:
                urls.append(url)

        out["indexed_urls"] = urls

    except Exception as e:
        logger.warning(f"Debug doc list failed: {e}")

    return out


# ----------------------------------------------------------
# /feedback — Widget Thumbs Up/Down
# ----------------------------------------------------------
from app.Day_19_E import save_answer_to_cache, update_cached_answer

@app.post("/feedback")
async def feedback(payload: dict = Body(...)):
    query = payload.get("query")
    answer = payload.get("answer")
    tag = payload.get("tag", "feedback")
    mode = payload.get("mode", "up")  # "up" or "down"

    if not query or not answer:
        return {"status": "error", "message": "Missing query or answer"}

    if mode == "down":
        # overwrite existing bad answer
        ok = update_cached_answer(query, answer, tag)
        return {"status": "updated" if ok else "failed"}

    # default: thumbs up = save new knowledge
    save_answer_to_cache(query, answer, tag)
    return {"status": "saved"}
