"""
FastAPI_Analytics.py
Production-safe analytics helper module.

Purpose:
- Store chat interactions
- Store lead-related events
- Provide safe non-crashing logging APIs
- Keep DB operations lightweight

Notes:
- NEVER import Streamlit here
- NEVER trigger heavy Chroma operations here
- SQLite is sufficient for Render (ephemeral but works)
"""

import sqlite3
import threading
from typing import Dict, Any
import time

from app.Day_19_A import ANALYTICS_DB_PATH, LEADS_DB_PATH

# -------------------------------------------------------------
# Thread-safe DB execution wrapper
# -------------------------------------------------------------
_db_lock = threading.Lock()


def _safe_execute(db_path: str, query: str, params: tuple = ()):
    """
    Safely execute SQL:
    - thread-safe
    - no crashes
    - auto-create DB if missing
    """
    try:
        with _db_lock:
            conn = sqlite3.connect(db_path, timeout=5, check_same_thread=False)
            cur = conn.cursor()
            cur.execute(query, params)
            conn.commit()
            conn.close()
    except Exception as e:
        print(f"[Analytics] DB execution error in {db_path}: {e}")


# -------------------------------------------------------------
# 1. Initialize analytics + leads database
# -------------------------------------------------------------
def _init_analytics_db():
    """
    Interactions log table:
    Stores each chatbot conversation turn.
    """
    create_table = """
        CREATE TABLE IF NOT EXISTS interactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT,
            user_query TEXT,
            bot_response TEXT,
            source TEXT,
            lead_score REAL,
            language TEXT,
            detected_intent TEXT,
            suggested_faqs TEXT
        );
    """
    _safe_execute(ANALYTICS_DB_PATH, create_table)


def _init_leads_db():
    """
    Lead scoring table.
    """
    create_table = """
        CREATE TABLE IF NOT EXISTS leads (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT,
            user_query TEXT,
            score REAL,
            contact_requested INTEGER,
            rag_distance REAL,
            turns INTEGER
        );
    """
    _safe_execute(LEADS_DB_PATH, create_table)


# Run initialization on import
_init_analytics_db()
_init_leads_db()


# -------------------------------------------------------------
# 2. Public logging functions
# -------------------------------------------------------------
def log_interaction(data: Dict[str, Any]):
    """
    Log a chat interaction.

    Expected fields:
        - user_query
        - bot_response
        - source ("rag", "cache", "fallback", "unclear")
        - lead_score
        - language
        - detected_intent  (optional)
        - suggested_faqs   (optional, JSON string)
    """
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")

    _safe_execute(
        ANALYTICS_DB_PATH,
        """
            INSERT INTO interactions 
            (timestamp, user_query, bot_response, source, lead_score, language, detected_intent, suggested_faqs)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?);
        """,
        (
            timestamp,
            data.get("user_query", ""),
            data.get("bot_response", ""),
            data.get("source", ""),
            float(data.get("lead_score", 0.0)),
            data.get("language", "en"),
            data.get("detected_intent", None),
            data.get("suggested_faqs", None),
        )
    )


def log_lead_event(
    query: str,
    score: float,
    contact_requested: bool = False,
    rag_distance: float = None,
    turns: int = None
):
    """
    Logs a lead scoring event to the leads table.
    """
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")

    _safe_execute(
        LEADS_DB_PATH,
        """
            INSERT INTO leads 
            (timestamp, user_query, score, contact_requested, rag_distance, turns)
            VALUES (?, ?, ?, ?, ?, ?);
        """,
        (
            timestamp,
            query,
            float(score),
            1 if contact_requested else 0,
            rag_distance,
            turns,
        )
    )


# -------------------------------------------------------------
# 3. Retrieval helpers (optional debug)
# -------------------------------------------------------------
def get_recent_interactions(limit: int = 50):
    try:
        with sqlite3.connect(ANALYTICS_DB_PATH) as conn:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT timestamp, user_query, bot_response, source, lead_score, 
                       language, detected_intent, suggested_faqs
                FROM interactions
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,)
            )
            return cur.fetchall()
    except Exception as e:
        print(f"[Analytics] Failed to load interactions: {e}")
        return []


def get_recent_leads(limit: int = 50):
    try:
        with sqlite3.connect(LEADS_DB_PATH) as conn:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT timestamp, user_query, score, contact_requested, rag_distance, turns
                FROM leads
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,)
            )
            return cur.fetchall()
    except Exception as e:
        print(f"[Analytics] Failed to load leads: {e}")
        return []
