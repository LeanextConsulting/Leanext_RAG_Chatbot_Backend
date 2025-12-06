# app/FastAPI_Analytics.py
"""
Production-Safe Analytics Logger for Railway
Stores:
- chat interactions
- lead events
"""

import sqlite3
import threading
import time
import os
import logging

from app.Day_19_A import ANALYTICS_DB_PATH
_lock = threading.Lock()

os.makedirs(os.path.dirname(ANALYTICS_DB_PATH), exist_ok=True)
logging.basicConfig(level=logging.INFO)


# -----------------------------------------------------
# DB Initialization
# -----------------------------------------------------
def init_analytics_db():
    try:
        conn = sqlite3.connect(ANALYTICS_DB_PATH, check_same_thread=False, timeout=5)
        cur = conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL;")

        cur.execute("""
            CREATE TABLE IF NOT EXISTS interactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT,
                user_query TEXT,
                bot_response TEXT,
                source TEXT,
                lead_score REAL,
                language TEXT
            );
        """)

        cur.execute("""
            CREATE TABLE IF NOT EXISTS leads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT,
                query TEXT,
                score REAL,
                contact_requested INTEGER,
                rag_distance REAL,
                turns INTEGER
            );
        """)

        conn.commit()
        conn.close()
        logging.info("[Analytics] DB initialized.")
    except Exception as e:
        logging.error(f"[Analytics] Init failed: {e}")


# Auto-initialize
init_analytics_db()


# -----------------------------------------------------
# Log chat interaction
# -----------------------------------------------------
def log_interaction(data: dict):
    try:
        with _lock:
            conn = sqlite3.connect(ANALYTICS_DB_PATH, check_same_thread=False, timeout=5)
            cur = conn.cursor()
            cur.execute("""
                INSERT INTO interactions (timestamp, user_query, bot_response, source, lead_score, language)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                time.strftime("%Y-%m-%d %H:%M:%S"),
                data.get("user_query"),
                data.get("bot_response"),
                data.get("source"),
                data.get("lead_score"),
                data.get("language")
            ))
            conn.commit()
            conn.close()
    except Exception as e:
        logging.error(f"[Analytics] Interaction log failed: {e}")


# -----------------------------------------------------
# Log lead event
# -----------------------------------------------------
def log_lead_event(query, score, contact_requested, rag_distance, turns):
    try:
        with _lock:
            conn = sqlite3.connect(ANALYTICS_DB_PATH, check_same_thread=False, timeout=5)
            cur = conn.cursor()
            cur.execute("""
                INSERT INTO leads (timestamp, query, score, contact_requested, rag_distance, turns)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                time.strftime("%Y-%m-%d %H:%M:%S"),
                query,
                score,
                1 if contact_requested else 0,
                rag_distance,
                turns
            ))
            conn.commit()
            conn.close()
    except Exception as e:
        logging.error(f"[Analytics] Lead log failed: {e}")
