"""Local SQLite storage. Every prediction query includes the signed-in owner."""
import sqlite3
from contextlib import contextmanager
from .preprocessing import ROOT

DB = ROOT / "yield.sqlite3"


@contextmanager
def connection():
    db = sqlite3.connect(DB, timeout=10)
    db.row_factory = sqlite3.Row
    try:
        with db:
            db.execute("PRAGMA foreign_keys=ON")
            yield db
    finally:
        db.close()


def initialize():
    with connection() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS users(
          id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL,
          phone TEXT NOT NULL, password TEXT NOT NULL, recovery TEXT UNIQUE NOT NULL,
          version INTEGER DEFAULT 1, created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS predictions(
          id INTEGER PRIMARY KEY AUTOINCREMENT, owner INTEGER NOT NULL REFERENCES users(id),
          crop TEXT, country TEXT, year INTEGER, rain REAL, pesticides REAL, temp REAL,
          yield_hg REAL, model TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE INDEX IF NOT EXISTS by_user ON predictions(owner,id);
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
            VALUES (?,?,?,?,?,?,?,?,?)""", (uid, crop, country, *values, result, model)).lastrowid)
        return keys


def history(uid):
    with connection() as db:
        return [dict(row) for row in db.execute(
            "SELECT * FROM predictions WHERE owner=? ORDER BY id DESC", (uid,))]


def delete(uid, record):
    with connection() as db:
        db.execute("DELETE FROM predictions WHERE owner=? AND id=?", (uid, record))

