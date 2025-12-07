"""
Day_19_C.py – Production-stable RAG Engine for Railway

Major fixes:
- Correct Gemini API request body format
- Fixed cache HIT block (ans was referenced before assignment)
- Uses Day_19_F for FAQ similarity (safer + persistent)
- Safe Chroma retrieval (no crashes on empty DB)
- Translation and fallback logic preserved
- FIXED: All return paths now return 9 values consistently
"""

import json
import time
import logging
import requests

from app.Day_19_A import (
    GEMINI_API_KEY, TOP_K_CHUNKS, AUTOCOMPLETE_K, QUERY_PREDICTION_THRESHOLD, get_gemini_api_url, GROQ_API_KEY, GROQ_API_URL, GROQ_MODEL,
    CLEANING_SYSTEM_PROMPT, FINAL_FALLBACK_MESSAGE, GEMINI_RAG_SYSTEM_PROMPT,
    SMALL_TALK_TRIGGERS, UNCLEAR_QUERY_THRESHOLD, RELATED_QS_LIMIT, BASE_URL,
    FAQ_COLLECTION_NAME, LANGUAGE_FAIL_MESSAGE, DEFAULT_LANGUAGE,
    UNCLEAR_QUERY_RESPONSE, LEAD_SCORE_WEIGHTS, LEAD_TRIGGER_KEYWORDS
)

from app.FastAPI_Analytics import log_interaction, log_lead_event
from app.Day_19_E import get_cached_answer, save_answer_to_cache
from app.language_middleware import LanguageTranslator

# Correct FAQ loader
from app.Day_19_F import get_similar_faqs, load_faq_suggestions

# Correct Chroma interface
from app.Day_19_B import get_kb_collection

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

language_translator = LanguageTranslator()


# ---------------------------------------------------------
# Small talk
# ---------------------------------------------------------
def check_small_talk(query: str):
    q = query.lower().strip()
    for key, resp in SMALL_TALK_TRIGGERS.items():
        if key in q:
            return resp
    return None


# ---------------------------------------------------------
# Gemini Helpers (cleaning + RAG)
# ---------------------------------------------------------
API_URL = get_gemini_api_url()
# ---------------------------------------------------------
# Groq Helper (Temporary Gemini Replacement)
# ---------------------------------------------------------
print("GROQ CALLED")

def _call_groq(system_prompt: str, text: str):
    """
    OpenAI-compatible Groq chat completion call (STRICT schema).
    """
    if not GROQ_API_KEY:
        return None, "Groq API key missing"

    payload = {
        "model": GROQ_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": text},
        ],
        "temperature": 0.2,
        "max_tokens": 512,
    }

    try:
        resp = requests.post(
            GROQ_API_URL,
            headers={
                "Authorization": f"Bearer {GROQ_API_KEY}",
                "Content-Type": "application/json",
            },
            json=payload,   # ✅ IMPORTANT: use json= not data=
            timeout=30,
        )

        resp.raise_for_status()
        data = resp.json()

        out = (
            data["choices"][0]["message"]["content"]
            .strip()
        )

        return out, None

    except Exception as e:
        logger.error(f"[Groq] Error: {e}")
        return None, str(e)




def _call_gemini(system_prompt: str, text: str):
    """
    Unified Gemini call.
    Fixes payload structure for Gemini 1.5 / Generative Language API.
    """

    if not GEMINI_API_KEY:
        return None, "Gemini API key missing"

    payload = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {"text": system_prompt},
                    {"text": text}
                ]
            }
        ]
    }


    try:
        resp = requests.post(
            API_URL,   # ✅ DO NOT append ?key again
            headers={"Content-Type": "application/json"},
            data=json.dumps(payload),
            timeout=30,
        )

        resp.raise_for_status()
        data = resp.json()

        try:
            out = (
                data["candidates"][0]["content"]["parts"][0]["text"]
                .strip()
            )
        except Exception:
            out = None

        return out, None

    except Exception as e:
        logger.error(f"[Gemini] Error: {e}")
        return None, str(e)


# def clean_query_with_gemini(raw_query: str):
#     cleaned, err = _call_gemini(CLEANING_SYSTEM_PROMPT, raw_query)
#     return cleaned or raw_query, err

def clean_query_with_groq(raw_query: str):
    cleaned, err = _call_groq(CLEANING_SYSTEM_PROMPT, raw_query)
    return cleaned or raw_query, err


# def generate_rag_answer(context: str, question: str):
#     prompt = f"CONTEXT:\n---\n{context}\n---\n\nUSER QUESTION:\n{question}"

#     answer, err = _call_gemini(GEMINI_RAG_SYSTEM_PROMPT, prompt)

#     if err or not answer:
#         return FINAL_FALLBACK_MESSAGE, "Gemini Error"

#     return answer, "Gemini API"

def generate_rag_answer(context: str, question: str):
    prompt = f"CONTEXT:\n---\n{context}\n---\n\nUSER QUESTION:\n{question}"

    answer, err = _call_groq(GEMINI_RAG_SYSTEM_PROMPT, prompt)

    if err or not answer:
        return FINAL_FALLBACK_MESSAGE, "Groq Error"

    return answer, "Groq API"


# ---------------------------------------------------------
# Retrieval
# ---------------------------------------------------------
def retrieve_context(query: str, collection, is_autocomplete=False):
    try:
        res = collection.query(
            query_texts=[query],
            n_results=AUTOCOMPLETE_K if is_autocomplete else TOP_K_CHUNKS,
            include=["documents", "metadatas", "distances"],
        )
    except Exception as e:
        logger.error(f"[Chroma Retrieval] {e}")
        return None, 1.0, []

    docs = (res.get("documents") or [[]])[0]
    metas = (res.get("metadatas") or [[]])[0]
    dists = (res.get("distances") or [[]])[0]

    if not docs:
        return None, 1.0, []

    top_k = []
    for doc, meta, dist in zip(docs, metas, dists):
        # ensure headings
        try:
            meta["headings"] = json.loads(meta.get("headings", "[]"))
        except Exception:
            meta["headings"] = []
        top_k.append({"document": doc, "metadata": meta, "distance": dist})

    # Autocomplete mode
    if is_autocomplete:
        suggestions = []
        for r in top_k:
            if r["distance"] < QUERY_PREDICTION_THRESHOLD:
                snippet = r["document"].split(".")[0].strip()
                if len(snippet.split()) > 3:
                    suggestions.append(f"Tell me about {snippet}...")
        return list(set(suggestions))[:5], 0.0, []

    # Build context
    blocks = []
    for r in top_k:
        src = r["metadata"].get("path", "Unknown")
        blocks.append(f"Source Page ({src}): {r['document']}")

    combined = "\n\n---\n\n".join(blocks)
    distance = top_k[0]["distance"]

    return combined, distance, [r["metadata"] for r in top_k]


# ---------------------------------------------------------
# Lead scoring
# ---------------------------------------------------------
def calculate_lead_score(query: str, history: str, distance: float) -> float:
    score = 0.0
    w = LEAD_SCORE_WEIGHTS

    if distance is not None and distance < w["distance_threshold"]:
        score += w["low_distance_score"]

    turns = len(history.split("|")) if history else 0
    score += min(turns, 3) * w["history_turn_score"]

    q = query.lower()
    for kw in LEAD_TRIGGER_KEYWORDS:
        if kw in q:
            score += w["keyword_score_trigger"]
            break

    return score


# ---------------------------------------------------------
# REGENERATE (always force RAG)
# ---------------------------------------------------------
def regenerate_answer(raw_query: str, collection, history_queries=""):

    english, lang_code = language_translator.to_english(raw_query)
    if lang_code.startswith("ERROR"):
        return (
            LANGUAGE_FAIL_MESSAGE, "Translation Error", 1.0,
            [], None, True, None, lang_code, 0.0
        )

    # cleaned, _ = clean_query_with_gemini(english)
    cleaned, _ = clean_query_with_groq(english)


    context, distance, meta_list = retrieve_context(cleaned, collection)
    lead_score = calculate_lead_score(cleaned, history_queries, distance)

    if distance > UNCLEAR_QUERY_THRESHOLD:
        fallback = language_translator.from_english(FINAL_FALLBACK_MESSAGE, lang_code)
        return (
            fallback, "Unclear (regen)", distance, meta_list,
            None, True, None, lang_code, lead_score
        )

    answer, source = generate_rag_answer(context, cleaned)
    translated = language_translator.from_english(answer, lang_code)

    tag = meta_list[0].get("canonical", "RAG-Regen") if meta_list else "RAG-Regen"
    cache_tuple = (cleaned, answer, tag)

    top_meta = meta_list[0] if meta_list else {}
    related_page = {
        "title": top_meta.get("title"),
        "url": top_meta.get("canonical") or top_meta.get("url")
    } if top_meta else None
    
    return (
        translated, source, distance, meta_list, related_page,
        False, cache_tuple, lang_code, lead_score
    )


# ---------------------------------------------------------
# MAIN: Cache → RAG
# ---------------------------------------------------------
def answer_query_with_cache_first(raw_query: str, collection, history_queries=""):

    # 1) Language detection
    english, lang_code = language_translator.to_english(raw_query)
    if lang_code.startswith("ERROR"):
        return (
            LANGUAGE_FAIL_MESSAGE, "Translation Error", 1.0,
            [], None, True, None, lang_code, 0.0
        )

    # 2) Small talk
    small = check_small_talk(english)
    if small:
        translated = language_translator.from_english(small, lang_code)
        return (
            translated, "Small Talk", None, [], None,
            False, None, lang_code, 0.0
        )

    # 3) Cache lookup (BUG FIXED)
    cached = get_cached_answer(english)
    if cached:
        ans, tag, matched = cached
        translated = language_translator.from_english(ans, lang_code)
        return (
            translated,
            f"Cache HIT ({matched[:20]}…)",
            None, [], None, False, None, lang_code, 0.0
        )

    # 4) Clean
    # cleaned, _ = clean_query_with_gemini(english)
    cleaned, _ = clean_query_with_groq(english)


    # 5) Retrieve
    context, distance, meta_list = retrieve_context(cleaned, collection)
    lead_score = calculate_lead_score(cleaned, history_queries, distance)

    # 6) Unclear → fallback
    if distance > UNCLEAR_QUERY_THRESHOLD:
        fallback = language_translator.from_english(UNCLEAR_QUERY_RESPONSE, lang_code)
        return (
            fallback, "Unclear", distance, meta_list, None,
            True, None, lang_code, lead_score
        )

    # 7) RAG answer
    answer, source = generate_rag_answer(context, cleaned)

    # Save cache
    if source not in ("Gemini Error", "Groq Error"):
        tag = meta_list[0].get("canonical", "RAG") if meta_list else "RAG"
        save_answer_to_cache(cleaned, answer, tag)


    # Translate back
    translated = language_translator.from_english(answer, lang_code)

    top_meta = meta_list[0] if meta_list else {}
    related_page = {
        "title": top_meta.get("title"),
        "url": top_meta.get("canonical") or top_meta.get("url")
    } if top_meta else None
    
    return (
        translated, source, distance, meta_list, related_page,
        False, None, lang_code, lead_score
    )