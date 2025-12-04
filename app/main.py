# app/main.py
"""
Leanext RAG FastAPI Backend
"""

from fastapi import FastAPI, Body, Response
from fastapi.middleware.cors import CORSMiddleware
import threading
import time
import logging

# ---- Core RAG logic ----
from app.Day_19_B import get_kb_collection
from app.Day_19_C import answer_query_with_cache_first, regenerate_answer

# ---- FAQ helpers ----
from app.Day_19_F import load_faq_suggestions

# ---- Debug helpers ----
from app.Day_19_E import get_index_stats, list_indexed_documents, init_cache_db
from app.Day_19_E import init_cache_db

# ---- Analytics ----
from app.FastAPI_Analytics import (
    log_interaction,
    log_lead_event,
)


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# ----------------------------------------------------
# FastAPI + CORS
# ----------------------------------------------------
app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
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
    Warm Chroma + load FAQ + initialize cache + analytics DBs.
    """
    time.sleep(1)
    logger.info("⏳ Background initialization started...")

    try:

        try:
            init_cache_db()
            logger.info("[Init] Cache DB initialized.")
        except Exception as cache_err:
            logger.warning(f"[Init] Cache DB init failed: {cache_err}")

        # 1) Warm KB
        try:
            _ = get_kb_collection()
            logger.info("[Init] ChromaDB main KB collection loaded successfully.")
        except Exception as chroma_err:
            logger.warning(f"[Init] Chroma warm-up failed: {chroma_err}")

        # 2) FAQ suggestions
        try:
            num_faqs = len(load_faq_suggestions())
            logger.info(f"[Init] FAQ suggestions cached: {num_faqs} items.")
        except Exception as faq_err:
            logger.warning(f"[Init] FAQ pre-warm failed: {faq_err}")

        # 3) Cache DB
        try:
            init_cache_db()
            logger.info("[Init] Cache DB initialized.")
        except Exception as e:
            logger.warning(f"[Init] Cache DB init failed: {e}")

        # 4) Analytics DB (auto-initialized by import)
        logger.info("[Init] Analytics DB ready (FastAPI_Analytics handles it).")

    except Exception as e:
        logger.error(f"[Init] Background init error: {e}")


threading.Thread(target=background_startup, daemon=True).start()

# ----------------------------------------------------
# CHAT ENDPOINT (real RAG pipeline)
# ----------------------------------------------------
@app.post("/chat")
async def chat(payload: dict = Body(...)):
    query = (payload.get("query") or "").strip()

    if not query:
        return {"response": "Please ask a question related to Leanext's services or solutions."}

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

        # ---------- Analytics Logging ----------
        log_interaction({
            "user_query": query,
            "bot_response": final_answer,
            "source": source,
            "lead_score": float(lead_score),
            "language": lang_code,
            "detected_intent": None,
            "suggested_faqs": None
        })

        # ---------- Lead logging ----------
        log_lead_event(
            query=query,
            score=float(lead_score),
            contact_requested=False,
            rag_distance=distance,
            turns=1
        )

        return {
            "response": final_answer,
            "source": source,
            "distance": distance,
            "lead_score": lead_score,
        }

    except Exception as e:
        logger.exception(f"/chat error: {e}")
        return {"response": "Sorry, I'm having trouble answering that right now. Please try again in a moment."}


# ----------------------------------------------------
# OPTIONS /chat
# ----------------------------------------------------
@app.options("/chat")
async def chat_options():
    return Response(status_code=200)


# ----------------------------------------------------
# DEBUG ENDPOINT
# ----------------------------------------------------
@app.get("/debug/indexed")
async def debug_indexed():
    data = {"indexed_urls": [], "last_index_run": None, "total_chunks": None}

    try:
        stats = get_index_stats()
        if isinstance(stats, dict):
            data.update(stats)
    except Exception as e:
        logger.warning(f"get_index_stats() failed: {e}")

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
# REGENERATE ENDPOINT
# ----------------------------------------------------
@app.post("/regenerate")
async def regen(payload: dict = Body(...)):
    query = (payload.get("query") or "").strip()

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
    ) = regenerate_answer(query, chroma_collection, history_queries="")

    return {
        "response": final_answer,
        "source": source,
        "distance": distance,
        "lead_score": lead_score,
        "metadata": meta_list,
    }

# ----------------------------------------------------
# DEMO BOOKING ENDPOINT
# ----------------------------------------------------
from app.demo_scheduler import save_demo_submission

@app.post("/schedule-demo")
async def schedule_demo(payload: dict = Body(...)):
    """
    Stores demo booking info when lead_score >= 4.
    No Google Meet or email logic yet.
    """
    name = (payload.get("name") or "").strip()
    email = (payload.get("email") or "").strip()
    demo_type = (payload.get("demo_type") or "").strip()

    # Basic validation
    if not name or not email or not demo_type:
        return {
            "success": False,
            "message": "Missing required fields."
        }

    # Save to SQL database
    ok = save_demo_submission(name, email, demo_type)

    if not ok:
        return {
            "success": False,
            "message": "Failed to save demo booking."
        }

    return {
        "success": True,
        "message": "Demo booking saved successfully."
    }

@app.post("/lead")
async def save_lead(payload: dict = Body(...)):
    from app.FastAPI_Analytics import log_lead_event

    name = payload.get("name", "")
    number = payload.get("number")
    email = payload.get("email")
    org = payload.get("org")
    demo_type = payload.get("demo_type")

    # Basic lead score = 5 (high intent)
    score = 5.0  

    log_lead_event(
        query=f"Lead: {name}",
        score=score,
        contact_requested=True,
        rag_distance=None,
        turns=None
    )

    return {"status": "ok", "message": "Lead saved"}
