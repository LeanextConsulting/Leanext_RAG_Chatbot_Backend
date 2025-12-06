# app/demo_scheduler.py
"""
Demo Scheduler Module — Railway Safe
Stores demo booking submissions in /data/demo.db
No Google Calendar, no emails — minimal, stable.
"""

import sqlite3
import logging
import time
import threading
import os

from app.Day_19_A import DEMO_DB_PATH
_lock = threading.Lock()

os.makedirs(os.path.dirname(DEMO_DB_PATH), exist_ok=True)

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")


# ------------------------------------------------------------
# 1. Initialize DB
# ------------------------------------------------------------
def init_demo_db():
    try:
        conn = sqlite3.connect(DEMO_DB_PATH, check_same_thread=False, timeout=5)
        cur = conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL;")
        cur.execute("""
            CREATE TABLE IF NOT EXISTS demo_schedule (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT,
                name TEXT,
                email TEXT,
                demo_type TEXT
            );
        """)
        conn.commit()
        conn.close()
        logging.info("[Demo Scheduler] DB initialized.")
    except Exception as e:
        logging.error(f"[Demo Scheduler] DB init failed: {e}")


# Auto-initialize
init_demo_db()


# ------------------------------------------------------------
# 2. Save demo submission
# ------------------------------------------------------------
def save_demo_submission(name: str, email: str, demo_type: str) -> bool:
    if not all([name, email, demo_type]):
        logging.warning("[Demo Scheduler] Missing required fields.")
        return False

    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")

    try:
        with _lock:
            conn = sqlite3.connect(DEMO_DB_PATH, check_same_thread=False, timeout=5)
            cur = conn.cursor()
            cur.execute("""
                INSERT INTO demo_schedule (timestamp, name, email, demo_type)
                VALUES (?, ?, ?, ?)
            """, (timestamp, name, email, demo_type))
            conn.commit()
            conn.close()

        logging.info(f"[Demo Scheduler] Saved demo request for {name}")
        return True

    except Exception as e:
        logging.error(f"[Demo Scheduler] Failed to save demo: {e}")
        return False
