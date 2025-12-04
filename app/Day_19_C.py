"""
Day_19_C.py
RAG Engine Module — production-ready version.

- Uses the unified ChromaDB client from Day_19_B.
- Handles:
    * Language translation
    * Cache-first logic
    * Small talk
    * RAG retrieval
    * FAQ similarity (via dedicated collection)
    * Lead scoring
"""

import json
import time
import logging
import requests

from .Day_19_A import (
    GEMINI_API_KEY, API_URL, TOP_K_CHUNKS, AUTOCOMPLETE_K, QUERY_PREDICTION_THRESHOLD,
    CLEANING_SYSTEM_PROMPT, FINAL_FALLBACK_MESSAGE, GEMINI_RAG_SYSTEM_PROMPT,
    SMALL_TALK_TRIGGERS, UNCLEAR_QUERY_THRESHOLD, RELATED_QS_LIMIT, BASE_URL,
    FAQ_COLLECTION_NAME, LANGUAGE_FAIL_MESSAGE, DEFAULT_LANGUAGE,
    UNCLEAR_QUERY_RESPONSE, LEAD_SCORE_WEIGHTS, LEAD_TRIGGER_KEYWORDS
)
from app.FastAPI_Analytics import log_interaction, log_lead_event
from .Day_19_E import get_cached_answer, save_answer_to_cache
from .language_middleware import LanguageTranslator

# NEW: Use unified chroma client / collection
from .Day_19_B import get_kb_collection, get_chroma_client


# -------------------------------
# Setup
# -------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)

language_translator = LanguageTranslator()


# -------------------------------
# Small Talk
# -------------------------------
def check_small_talk(query: str):
    """ Check for English small-talk patterns. """
    normalized_query = query.lower()
    for key, response in SMALL_TALK_TRIGGERS.items():
        if key in normalized_query:
            return response
    return None


# -------------------------------
# Query Cleaning (Gemini)
# -------------------------------
def clean_query_with_gemini(raw_query: str):
    """Uses Gemini to correct spelling & grammar."""
    if not GEMINI_API_KEY:
        return raw_query, "[ERROR: Gemini API Key Missing]"

    payload = {
        "contents": [{"parts": [{"text": raw_query}]}],
        "systemInstruction": {"parts": [{"text": CLEANING_SYSTEM_PROMPT}]},
    }

    try:
        response = requests.post(
            API_URL,
            headers={'Content-Type': 'application/json'},
            data=json.dumps(payload),
            timeout=10
        )
        response.raise_for_status()
        result = response.json()

        candidates = result.get("candidates")
        if not candidates:
            return raw_query, "[WARNING: No candidates returned]"

        cleaned_text = (
            candidates[0]
            .get("content", {})
            .get("parts", [{}])[0]
            .get("text", raw_query)
            .strip()
        )
        return cleaned_text, None

    except Exception as e:
        logging.error(f"Query Cleaning Failed: {e}")
        return raw_query, f"[ERROR: Query Cleaning Failed: {e}]"


# -------------------------------
# RAG Retrieval
# -------------------------------
def retrieve_context(query, collection, is_autocomplete=False, history_queries=""):
    """
    Retrieves top-K relevant chunks from ChromaDB.
    """
    n_results = AUTOCOMPLETE_K if is_autocomplete else TOP_K_CHUNKS
    effective_query = query

    try:
        results = collection.query(
            query_texts=[effective_query],
            n_results=n_results,
            include=['documents', 'metadatas', 'distances']
        )
    except Exception as e:
        logging.error(f"ChromaDB Retrieval Error: {e}")
        return None, 1.0, []

    if not results or not results["documents"] or not results["documents"][0]:
        return None, 1.0, []

    documents = results["documents"][0]
    metadatas = results["metadatas"][0]
    distances = results["distances"][0]

    top_k = []
    for doc, meta, dist in zip(documents, metadatas, distances):
        try:
            meta["headings"] = json.loads(meta.get("headings", "[]"))
        except json.JSONDecodeError:
            meta["headings"] = []
        top_k.append({"document": doc, "metadata": meta, "distance": dist})

    # Autocomplete mode → return phrase suggestions
    if is_autocomplete:
        unique_snippets = set()
        for res in top_k:
            if res["distance"] < QUERY_PREDICTION_THRESHOLD:
                snippet = res["document"].strip().split(".")[0].strip()
                if (
                    len(snippet.split()) > 3
                    and not snippet.lower().startswith("source page")
                ):
                    suggestion = f"Tell me about {snippet}..."
                    unique_snippets.add(suggestion)
        return list(unique_snippets)[:5], 0.0, []

    # Normal mode → build context
    context_parts = []
    for res in top_k:
        source = res["metadata"].get("path", "Unknown")
        context_parts.append(f"Source Page ({source}): {res['document']}")

    combined_context = "\n\n---\n\n".join(context_parts)
    best_distance = top_k[0]["distance"]

    return combined_context, best_distance, [res["metadata"] for res in top_k]


# -------------------------------
# FAQ Similarity
# -------------------------------
def get_similar_faq_suggestions(query, limit=3):
    """
    Returns similar FAQs from the dedicated FAQ collection.
    """
    try:
        client = get_chroma_client()
        faq_collection = client.get_or_create_collection(FAQ_COLLECTION_NAME)
    except Exception as e:
        logging.error(f"FAQ Collection Load Error: {e}")
        return []

    try:
        results = faq_collection.query(
            query_texts=[query],
            n_results=limit,
            include=['metadatas']
        )
        if results and results.get("metadatas") and results["metadatas"][0]:
            return [
                meta["question"]
                for meta in results["metadatas"][0]
                if "question" in meta
            ]
        return []
    except Exception as e:
        logging.error(f"FAQ similarity failure: {e}")
        return []


# -------------------------------
# Lead Score
# -------------------------------
def calculate_lead_score(query: str, history: str, distance: float) -> float:
    score = 0.0
    w = LEAD_SCORE_WEIGHTS

    # 1) RAG distance relevance
    if distance is not None and distance < w["distance_threshold"]:
        score += w["low_distance_score"]

    # 2) History depth
    turns = len(history.split("|")) if history.strip() else 0
    score += min(turns, 3) * w["history_turn_score"]

    # 3) Intent keywords
    q = query.lower()
    for kw in LEAD_TRIGGER_KEYWORDS:
        if kw in q:
            score += w["keyword_score_trigger"]
            break

    return score


# -------------------------------
# REGENERATE answer (force RAG)
# -------------------------------
def regenerate_answer(raw_query: str, chroma_collection, history_queries=""):
    """Force a pure RAG answer (skip cache)."""

    # 1) Translate
    english_query, lang_code = language_translator.to_english(raw_query)
    if lang_code.startswith("ERROR"):
        return (
            LANGUAGE_FAIL_MESSAGE, "Translation Error", 1.0, [],
            True, None, lang_code.split("-")[1], 0.0
        )

    # 2) Clean
    cleaned_q, _ = clean_query_with_gemini(english_query)

    # 3) Retrieve
    context, distance, meta_list = retrieve_context(
        cleaned_q, chroma_collection, history_queries=history_queries
    )

    lead_score = calculate_lead_score(cleaned_q, history_queries, distance)
    is_unclear = distance is None or distance > UNCLEAR_QUERY_THRESHOLD

    if is_unclear:
        final_answer = FINAL_FALLBACK_MESSAGE
        source = "Regen Failed (Unclear)"
    else:
        # RAG generation
        prompt = (
            f"CONTEXT:\n---\n{context or 'Use company knowledge'}\n---\n\n"
            f"USER QUESTION: {cleaned_q}"
        )
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "systemInstruction": {"parts": [{"text": GEMINI_RAG_SYSTEM_PROMPT}]},
        }

        try:
            start = time.time()
            resp = requests.post(API_URL, headers={'Content-Type': 'application/json'},
                                 data=json.dumps(payload), timeout=30)
            resp.raise_for_status()

            result = resp.json()
            final_answer = (
                result.get("candidates", [{}])[0]
                .get("content", {}).get("parts", [{}])[0]
                .get("text", FINAL_FALLBACK_MESSAGE)
                .strip()
            )
            source = f"Gemini API (Regenerated: {time.time()-start:.1f}s)"

        except Exception:
            final_answer = FINAL_FALLBACK_MESSAGE
            source = "Gemini Error (Regen)"

    # Translate back
    translated = language_translator.from_english(final_answer, lang_code)

    # Cache prep
    cache_tuple = None
    if (not is_unclear) and (not source.startswith("Gemini Error")):
        tag = meta_list[0].get("canonical", "RAG-Regen") if meta_list else "RAG-Regen"
        cache_tuple = (cleaned_q, final_answer, tag)

    return (
        translated, source, distance, meta_list,
        is_unclear, cache_tuple, lang_code, lead_score
    )


# -------------------------------
# CACHE-FIRST Answer
# -------------------------------
def answer_query_with_cache_first(raw_query: str, chroma_collection, history_queries=""):
    """ Primary inference flow: cache → RAG → translation """

    # 1) Translate
    english, lang_code = language_translator.to_english(raw_query)
    if lang_code.startswith("ERROR"):
        return (
            LANGUAGE_FAIL_MESSAGE, "Translation Error", 1.0, [],
            True, None, lang_code.split("-")[1], 0.0
        )

    # 2) Small talk
    small = check_small_talk(english)
    if small:
        log_interaction({
            "user_query": english,
            "bot_response": small,
            "source": "small_talk",
            "lead_score": 0.0,
            "language": lang_code
        })

        translated = language_translator.from_english(small, lang_code)
        return translated, "Small Talk Response", None, [], False, None, lang_code, 0.0

    # 3) Cache lookup
    cached = get_cached_answer(english)
    if cached:
        log_interaction({
            "user_query": english,
            "bot_response": ans,
            "source": "cache",
            "lead_score": 0.0,
            "language": lang_code
        })
        ans, tag, matched = cached
        translated = language_translator.from_english(ans, lang_code)
        return (
            translated,
            f"Cache HIT (Matched: '{matched[:20]}...')",
            None, [], False, None, lang_code, 0.0
        )

    # 4) Clean
    cleaned_q, _ = clean_query_with_gemini(english)

    # 5) Retrieve
    context, distance, meta_list = retrieve_context(
        cleaned_q, chroma_collection, history_queries=history_queries
    )

    lead_score = calculate_lead_score(cleaned_q, history_queries, distance)
    is_unclear = (distance is not None) and (distance > UNCLEAR_QUERY_THRESHOLD)

    # If unclear, produce fallback message
    if is_unclear:
        unclear_translated = language_translator.from_english(
            UNCLEAR_QUERY_RESPONSE, lang_code
        )
        log_interaction({
            "user_query": cleaned_q,
            "bot_response": UNCLEAR_QUERY_RESPONSE,
            "source": "unclear",
            "lead_score": lead_score,
            "language": lang_code
        })

        return (
            unclear_translated, "Unclear Query", distance,
            meta_list, True, None, lang_code, lead_score
        )

    # 6) Generate RAG answer
    prompt = (
        f"CONTEXT:\n---\n{context or 'Use company knowledge'}\n---\n\n"
        f"USER QUESTION: {cleaned_q}"
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "systemInstruction": {"parts": [{"text": GEMINI_RAG_SYSTEM_PROMPT}]},
    }

    try:
        start = time.time()
        resp = requests.post(API_URL, headers={'Content-Type': 'application/json'},
                             data=json.dumps(payload), timeout=30)
        resp.raise_for_status()

        result = resp.json()
        english_answer = (
            result.get("candidates", [{}])[0]
            .get("content", {}).get("parts", [{}])[0]
            .get("text", FINAL_FALLBACK_MESSAGE)
            .strip()
        )
        source = f"Gemini API (Fetch: {time.time()-start:.1f}s)"

    except Exception:
        english_answer = FINAL_FALLBACK_MESSAGE
        source = "Gemini Error"

    # 7) Cache if successful RAG
    if not source.startswith("Gemini Error") and english_answer != FINAL_FALLBACK_MESSAGE:
        tag = meta_list[0].get("canonical", "RAG") if meta_list else "RAG"
        save_answer_to_cache(cleaned_q, english_answer, tag)

    # Translate back
    translated = language_translator.from_english(english_answer, lang_code)
    # Log interaction
    log_interaction({
        "user_query": cleaned_q,
        "bot_response": english_answer,
        "source": "rag",
        "lead_score": lead_score,
        "language": lang_code,
        "detected_intent": None,
        "suggested_faqs": None
    })

    # Log lead event
    log_lead_event(
        query=cleaned_q,
        score=lead_score,
        contact_requested=False,
        rag_distance=distance,
        turns=len(history_queries.split("|")) if history_queries else 0
    )

    return (
        translated, source, distance,
        meta_list, False, None, lang_code, lead_score
    )
