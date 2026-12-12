"""SQLite access layer: schema, connections, seeding and small helpers."""

import sqlite3
from datetime import datetime
from pathlib import Path

from flask import g
from werkzeug.security import generate_password_hash

import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS admins (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT    NOT NULL UNIQUE,
    password_hash TEXT    NOT NULL,
    created_at    TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS users (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL,
    employee_id TEXT    UNIQUE,
    department  TEXT,
    active      INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
    created_at  TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS face_encodings (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    frame_index INTEGER NOT NULL,
    encoding    BLOB    NOT NULL,
    created_at  TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS consent (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    given      INTEGER NOT NULL CHECK (given IN (0, 1)),
    consent_at TEXT    NOT NULL,
    note       TEXT
);

CREATE TABLE IF NOT EXISTS attendance (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    date       TEXT    NOT NULL,
    check_in   TEXT    NOT NULL,
    status     TEXT    NOT NULL DEFAULT 'Present'
                       CHECK (status IN ('Present', 'Late', 'Absent')),
    method     TEXT    NOT NULL DEFAULT 'auto'
                       CHECK (method IN ('auto', 'manual')),
    confidence REAL,
    marked_by  TEXT,
    created_at TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    UNIQUE (user_id, date)
);

CREATE TABLE IF NOT EXISTS audit_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    admin_id   INTEGER,
    action     TEXT    NOT NULL,
    entity     TEXT,
    entity_id  INTEGER,
    details    TEXT,
    created_at TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE INDEX IF NOT EXISTS idx_attendance_date ON attendance(date);
CREATE INDEX IF NOT EXISTS idx_encodings_user  ON face_encodings(user_id);
CREATE INDEX IF NOT EXISTS idx_audit_created   ON audit_log(created_at);
"""


def connect(path: str | Path | None = None) -> sqlite3.Connection:
    """Open a connection with row access by name and foreign keys enforced."""
    db_path = Path(path or config.DATABASE_PATH)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def get_db() -> sqlite3.Connection:
    """Request-scoped connection used by Flask views."""
    if "db" not in g:
        g.db = connect()
    return g.db


def close_db(_exc: BaseException | None = None) -> None:
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)
        conn.commit()


def get_admin(username: str):
    return get_db().execute(
        "SELECT * FROM admins WHERE username = ?", (username,)
    ).fetchone()


def seed_admin(password: str | None = None, username: str | None = None) -> tuple[bool, bool]:
    """Create the default admin.

    Returns (created, used_fallback_password). Never stores plaintext.
    """
    username = username or config.ADMIN_USERNAME
    used_fallback = False
    if not password:
        password = config.ADMIN_PASSWORD
    if not password:
        password = config.FALLBACK_ADMIN_PASSWORD
        used_fallback = True

    init_db()
    with connect() as conn:
        exists = conn.execute(
            "SELECT id FROM admins WHERE username = ?", (username,)
        ).fetchone()
        if exists:
            return False, used_fallback
        conn.execute(
            "INSERT INTO admins (username, password_hash) VALUES (?, ?)",
            (username, generate_password_hash(password)),
        )
        conn.commit()
    return True, used_fallback


def log_audit(action, entity=None, entity_id=None, details=None, admin_id=None) -> None:
    """Write an audit row on its own connection so it also works from threads."""
    with connect() as conn:
        conn.execute(
            "INSERT INTO audit_log (admin_id, action, entity, entity_id, details)"
            " VALUES (?, ?, ?, ?, ?)",
            (admin_id, action, entity, entity_id, details),
        )
        conn.commit()


def today_str() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def now_time_str() -> str:
    return datetime.now().strftime("%H:%M:%S")


def fetch_known_encodings():
    """Active users and their stored encoding blobs."""
    with connect() as conn:
        return conn.execute(
            "SELECT e.user_id, e.encoding, u.name FROM face_encodings e"
            " JOIN users u ON u.id = e.user_id WHERE u.active = 1"
            " ORDER BY e.user_id, e.frame_index"
        ).fetchall()


def mark_attendance(
    user_id: int,
    method: str = "auto",
    confidence: float | None = None,
    marked_by: str | None = None,
    date: str | None = None,
    check_in: str | None = None,
    status: str = "Present",
) -> tuple[str, dict]:
    """Insert once per user/day; returns ("marked"|"duplicate", record)."""
    date = date or today_str()
    check_in = check_in or now_time_str()
    with connect() as conn:
        existing = conn.execute(
            "SELECT * FROM attendance WHERE user_id = ? AND date = ?", (user_id, date)
        ).fetchone()
        if existing:
            return "duplicate", dict(existing)
        try:
            cur = conn.execute(
                "INSERT INTO attendance (user_id, date, check_in, status, method,"
                " confidence, marked_by) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (user_id, date, check_in, status, method, confidence, marked_by),
            )
            conn.commit()
        except sqlite3.IntegrityError:
            existing = conn.execute(
                "SELECT * FROM attendance WHERE user_id = ? AND date = ?", (user_id, date)
            ).fetchone()
            return "duplicate", dict(existing) if existing else {}
        row = conn.execute("SELECT * FROM attendance WHERE id = ?", (cur.lastrowid,)).fetchone()
        return "marked", dict(row)


def upsert_manual_attendance(
    user_id: int,
    date: str,
    check_in: str,
    status: str,
    admin_id: int | None,
    admin_username: str | None,
) -> str:
    """Admin correction: insert or update, always method='manual', always audited."""
    with connect() as conn:
        existing = conn.execute(
            "SELECT id FROM attendance WHERE user_id = ? AND date = ?",
            (user_id, date),
        ).fetchone()
        if existing:
            conn.execute(
                "UPDATE attendance SET check_in = ?, status = ?, method = 'manual',"
                " marked_by = ?, confidence = NULL WHERE id = ?",
                (check_in, status, admin_username, existing["id"]),
            )
            action = "attendance_corrected"
        else:
            conn.execute(
                "INSERT INTO attendance (user_id, date, check_in, status, method,"
                " marked_by) VALUES (?, ?, ?, ?, 'manual', ?)",
                (user_id, date, check_in, status, admin_username),
            )
            action = "attendance_manually_marked"
        conn.commit()
    log_audit(action, entity="attendance", entity_id=user_id,
              details=f"date={date} time={check_in} status={status}", admin_id=admin_id)
    return action


def delete_user(user_id: int, admin_id: int | None, admin_username: str | None) -> bool:
    """Delete a user; encodings, consent and attendance cascade."""
    with connect() as conn:
        row = conn.execute("SELECT name FROM users WHERE id = ?", (user_id,)).fetchone()
        if not row:
            return False
        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
        conn.commit()
    log_audit("user_deleted", entity="user", entity_id=user_id,
              details=f"name={row['name']} (encodings, consent and attendance removed)",
              admin_id=admin_id)
    return True
