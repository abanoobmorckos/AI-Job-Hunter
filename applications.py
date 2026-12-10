"""SQLite storage for job applications.

Status flow:
    proposed  -> sent to Telegram, waiting for Apply / Skip
    skipped   -> Skip pressed
    sent      -> application email sent from Gmail
    manual    -> Apply pressed, the posting needs a website form: the link and texts were sent
    applied   -> "I applied" pressed for a manual application
    replied / interview / info / rejected -> after an employer reply
"""

import sqlite3
from datetime import datetime, timedelta, timezone

DB_NAME = "jobs.db"

STATUSES = ["proposed", "skipped", "sent", "manual", "applied", "replied", "interview",
            "info", "rejected"]


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def connect(db=DB_NAME):
    connection = sqlite3.connect(db)
    connection.row_factory = sqlite3.Row
    return connection


def create_tables(db=DB_NAME):
    with connect(db) as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS applications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_url TEXT UNIQUE,
                title TEXT,
                company TEXT,
                location TEXT,
                reason TEXT,
                score REAL,
                apply_email TEXT,
                company_domain TEXT,
                cover_letter TEXT,
                status TEXT,
                proposed_at TEXT,
                decided_at TEXT,
                applied_at TEXT,
                gmail_thread_id TEXT,
                last_reply_at TEXT,
                notes TEXT
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS seen_replies (
                message_id TEXT PRIMARY KEY,
                application_id INTEGER,
                kind TEXT,
                seen_at TEXT
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS bot_state (
                key TEXT PRIMARY KEY,
                value TEXT
            )
        """)


def get_state(key, default=None, db=DB_NAME):
    with connect(db) as connection:
        row = connection.execute("SELECT value FROM bot_state WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def set_state(key, value, db=DB_NAME):
    with connect(db) as connection:
        connection.execute(
            "INSERT INTO bot_state (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, str(value)))


def already_known(job_url, title, company, db=DB_NAME):
    """True if this job, or the same title at the same company, was already proposed."""
    with connect(db) as connection:
        row = connection.execute(
            "SELECT 1 FROM applications WHERE job_url = ? "
            "OR (lower(title) = lower(?) AND lower(company) = lower(?))",
            (job_url, title or "", company or "")).fetchone()
    return row is not None


def add_proposal(job, decision, score, letter, apply_email, company_domain, db=DB_NAME):
    with connect(db) as connection:
        cursor = connection.execute("""
            INSERT OR IGNORE INTO applications
                (job_url, title, company, location, reason, score, apply_email, company_domain,
                 cover_letter, status, proposed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'proposed', ?)
        """, (job["url"], job.get("title"), job.get("company"), job.get("location"),
              decision["reason"], score, apply_email, company_domain, letter, now_iso()))
        return cursor.lastrowid


def get(app_id, db=DB_NAME):
    with connect(db) as connection:
        row = connection.execute("SELECT * FROM applications WHERE id = ?", (app_id,)).fetchone()
    return dict(row) if row else None


def update(app_id, db=DB_NAME, **fields):
    if not fields:
        return
    columns = ", ".join(f"{name} = ?" for name in fields)
    with connect(db) as connection:
        connection.execute(f"UPDATE applications SET {columns} WHERE id = ?",
                           (*fields.values(), app_id))


def proposed_today(db=DB_NAME):
    start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    with connect(db) as connection:
        return connection.execute(
            "SELECT COUNT(*) FROM applications WHERE proposed_at >= ?",
            (start.isoformat(),)).fetchone()[0]


def by_status(statuses, db=DB_NAME):
    marks = ",".join("?" for _ in statuses)
    with connect(db) as connection:
        rows = connection.execute(
            f"SELECT * FROM applications WHERE status IN ({marks})", tuple(statuses)).fetchall()
    return [dict(r) for r in rows]


def reply_seen(message_id, db=DB_NAME):
    with connect(db) as connection:
        return connection.execute("SELECT 1 FROM seen_replies WHERE message_id = ?",
                                  (message_id,)).fetchone() is not None


def mark_reply(message_id, app_id, kind, db=DB_NAME):
    with connect(db) as connection:
        connection.execute("INSERT OR IGNORE INTO seen_replies VALUES (?, ?, ?, ?)",
                           (message_id, app_id, kind, now_iso()))


def summary(days=7, db=DB_NAME):
    since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    with connect(db) as connection:
        rows = connection.execute(
            "SELECT status, COUNT(*) AS n FROM applications WHERE proposed_at >= ? "
            "GROUP BY status", (since,)).fetchall()
    return {row["status"]: row["n"] for row in rows}
