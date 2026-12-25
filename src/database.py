"""SQLite or managed PostgreSQL storage. Every prediction query includes the signed-in owner."""
import sqlite3
import logging
from contextlib import contextmanager
from contextvars import ContextVar

_demo = ContextVar("demo_db", default=None)


@contextmanager
def demo_storage(conn):
    token = _demo.set(conn)
    try:
        yield
    finally:
        _demo.reset(token)


def new_demo():
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    with demo_storage(conn):
        initialize()
        with conn:
            conn.execute("INSERT INTO users(name,email,phone,password,recovery) VALUES(?,?,?,?,?)",
                         ("Guest", "guest@example.invalid", "Demo", "", ""))
    return conn

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Set this to an existing persistent mount. Never silently fall back on a typo.
def storage_directory():
    configured = os.environ.get("AGRIVISION_DATA_DIR")
    if configured:
        return (ROOT / configured).resolve()
    mount = Path("/var/data")
    if os.environ.get("RENDER") and mount.is_mount():
        return mount
    return ROOT


DATA_DIR = storage_directory()
DB = DATA_DIR / "yield.sqlite3"
_LOCAL_PATH = DB


def database_variable():
    # Prefer the dedicated database when both variables are configured.
    return next((key for key in ("AGRIVISION_DATABASE_URL", "DATABASE_URL")
                 if key in os.environ), None)


def postgres():
    # Explicitly overridden database paths (including isolated tests) stay local.
    return _demo.get() is None and DB == _LOCAL_PATH and os.getenv("AGRIVISION_BACKEND", "sqlite").lower() == "postgres"


class StorageError(Exception):
    pass


def temporary_host():
    return bool(os.environ.get("RENDER")) and DATA_DIR == ROOT and not postgres()


def storage_status():
    if postgres():
        return "connected database"
    if temporary_host():
        return "temporary Render storage"
    return "configured account file" if DATA_DIR != ROOT else "local account file"


def empty_accounts():
    with connection() as db:
        return db.execute("SELECT 1 FROM users LIMIT 1").fetchone() is None


@contextmanager
def connection():
    if _demo.get() is not None:
        with _demo.get() as conn:
            yield conn
        return
    if postgres():
        from .cloud_db import transaction
        with transaction() as remote:
            yield remote
        return
    try:
        db = sqlite3.connect(DB, timeout=10)
    except sqlite3.Error as exc:
        logging.error("SQLite open failed (%s)", type(exc).__name__)
        raise
    db.row_factory = sqlite3.Row
    try:
        with db:
            db.execute("PRAGMA foreign_keys=ON")
            yield db
    except sqlite3.Error as exc:
        logging.error("SQLite transaction failed (%s)", getattr(exc, "sqlite_errorname", type(exc).__name__))
        raise
    finally:
        db.close()


def initialize():
    with connection() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS users(
          id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL,
          phone TEXT NOT NULL, password TEXT NOT NULL, recovery TEXT UNIQUE NOT NULL,
          version INTEGER DEFAULT 1, created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE INDEX IF NOT EXISTS normalized_email ON users(LOWER(TRIM(email)));
        CREATE TABLE IF NOT EXISTS predictions(
          id INTEGER PRIMARY KEY AUTOINCREMENT, owner INTEGER NOT NULL REFERENCES users(id),
          crop TEXT, country TEXT, year INTEGER, rain REAL, pesticides REAL, temp REAL,
          yield_hg REAL, model TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE INDEX IF NOT EXISTS by_user ON predictions(owner,id);
        CREATE TABLE IF NOT EXISTS assistant_history(
          id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL REFERENCES users(id),
          conversation TEXT NOT NULL, question TEXT NOT NULL, answer TEXT NOT NULL,
          category TEXT NOT NULL, source TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE INDEX IF NOT EXISTS chat_by_owner ON assistant_history(user_id,id);
        CREATE TABLE IF NOT EXISTS login_sessions(
          digest TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
          version INTEGER NOT NULL, duration INTEGER NOT NULL, expires REAL NOT NULL);
        CREATE INDEX IF NOT EXISTS session_expiry ON login_sessions(expires);
        """)


def profile(uid):
    with connection() as db:
        row = db.execute(
            "SELECT id,name,email,phone,created,version FROM users WHERE id=?",
            (uid,)
        ).fetchone()

        return dict(row) if row is not None else None



def save(uid, country, values, results, model):
    with connection() as db:
        keys = []
        for crop, result in results.items():
            keys.append(db.execute("""INSERT INTO predictions
            (owner,crop,country,year,rain,pesticides,temp,yield_hg,model)
            VALUES (?,?,?,?,?,?,?,?,?) RETURNING id""",
                (uid, crop, country, *values, result, model)).fetchone()["id"])
        return keys


def history(uid):
    with connection() as db:
        return [dict(row) for row in db.execute(
            "SELECT * FROM predictions WHERE owner=? ORDER BY id DESC", (uid,))]


def delete(uid, record):
    with connection() as db:
        db.execute("DELETE FROM predictions WHERE owner=? AND id=?", (uid, record))



def log_answer(uid, conversation, question, answer, category, source):
    with connection() as db:
        db.execute("""INSERT INTO assistant_history
            (user_id,conversation,question,answer,category,source) VALUES (?,?,?,?,?,?)""",
            (uid, conversation, question, answer, category, source))


def chats(uid):
    with connection() as db:
        return [dict(r) for r in db.execute(
            "SELECT * FROM assistant_history WHERE user_id=? ORDER BY id DESC", (uid,))]


def delete_chat(uid, entry=None):
    with connection() as db:
        if entry is None:
            db.execute("DELETE FROM assistant_history WHERE user_id=?", (uid,))
        else:
            db.execute("DELETE FROM assistant_history WHERE user_id=? AND id=?", (uid, entry))


def clear_predictions(uid):
    with connection() as db:
        db.execute("DELETE FROM predictions WHERE owner=?", (uid,))
