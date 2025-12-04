"""
Demo Scheduler Module (Minimal Version for Lead Score-Based Triggering)

Current Purpose:
- Store demo booking submissions in the analytics database under 'demo_schedule'.
- No calendar creation, no email sending, no API dependencies.

Later:
- We can re-enable Google Meet + email from this same file without breaking anything.
"""

import logging
import time
import sqlite3
from typing import Optional

from app.Day_19_A import ANALYTICS_DB_PATH

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")


# --------------------------------------------------------
# 1. Ensure demo_schedule table exists
# --------------------------------------------------------

def _init_demo_schedule_table():
    try:
        conn = sqlite3.connect(ANALYTICS_DB_PATH, timeout=5)
        cur = conn.cursor()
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
        logging.info("[Demo Scheduler] demo_schedule table ready.")
    except Exception as e:
        logging.error(f"[Demo Scheduler] Failed to initialize table: {e}")


# Run table initialization immediately
_init_demo_schedule_table()


# --------------------------------------------------------
# 2. Store demo submission (NO API / NO Google / NO Email)
# --------------------------------------------------------

def save_demo_submission(name: str, email: str, demo_type: str) -> bool:
    """
    Stores the user-submitted demo request when lead_score >= 4.
    This function is intentionally minimal and safe.
    """
    if not email or not name or not demo_type:
        logging.warning("[Demo Scheduler] Missing required fields. Skipping save.")
        return False

    try:
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")

        conn = sqlite3.connect(ANALYTICS_DB_PATH, timeout=5)
        cur = conn.cursor()

        cur.execute(
            """
            INSERT INTO demo_schedule (timestamp, name, email, demo_type)
            VALUES (?, ?, ?, ?);
            """,
            (timestamp, name, email, demo_type)
        )

        conn.commit()
        conn.close()

        logging.info(f"[Demo Scheduler] Demo submission saved for {name} ({email})")
        return True

    except Exception as e:
        logging.error(f"[Demo Scheduler] Failed to save submission: {e}")
        return False


# --------------------------------------------------------
# 3. Optional: Retrieval for debug
# --------------------------------------------------------

def get_recent_demo_submissions(limit: int = 50):
    try:
        conn = sqlite3.connect(ANALYTICS_DB_PATH)
        cur = conn.cursor()

        cur.execute(
            """
            SELECT timestamp, name, email, demo_type
            FROM demo_schedule
            ORDER BY id DESC
            LIMIT ?;
            """,
            (limit,)
        )
        rows = cur.fetchall()
        conn.close()
        return rows

    except Exception as e:
        logging.error(f"[Demo Scheduler] Failed to load submissions: {e}")
        return []
