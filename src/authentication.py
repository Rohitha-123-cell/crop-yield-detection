
"""Local accounts with salted passwords and rotating recovery codes."""

import logging
import hashlib
import hmac
import re
import secrets
import sqlite3

from .database import connection, postgres


def details(name, email, phone):
    name, email = name.strip(), email.strip().lower()
    phone = re.sub(r"[ ()-]", "", phone)

    if not 2 <= len(name) <= 70 or not name.isprintable() or not any(c.isalpha() for c in name):
        raise ValueError("Enter a full name of 2–70 characters.")

    validate_email(email)

    if not re.fullmatch(r"\+?[0-9]{7,15}", phone):
        raise ValueError("Use 7–15 phone digits with an optional leading +.")

    return name, email, phone


def validate_email(email):
    label = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"

    if len(email) > 254 or not re.fullmatch(
        rf"[a-z0-9_+%-]+(?:\.[a-z0-9_+%-]+)*@(?:{label}\.)+[a-z]{{2,63}}",
        email
    ):
        raise ValueError("Enter a valid email address.")


def digest(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600000)


def credentials(password, confirm):
    if password != confirm:
        raise ValueError("Passwords must match.")

    if not 12 <= len(password) <= 128 or not all(
        re.search(p, password) for p in ("[a-z]", "[A-Z]", "[0-9]")
    ):
        raise ValueError("Use 12–128 characters with uppercase, lowercase and a number.")

    salt = secrets.token_bytes(16)

    return (salt + digest(password, salt)).hex(), secrets.token_urlsafe(24)


def token_hash(code):
    return hashlib.sha256(code.strip().encode()).hexdigest()


def register(name, email, phone, password, confirm):
    fields = details(name, email, phone)
    encoded, code = credentials(password, confirm)

    with connection() as db:
        if not postgres():
            db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM users WHERE LOWER(TRIM(email))=?", (fields[1],)).fetchone():
            raise sqlite3.IntegrityError("Duplicate account")
        db.execute(
            "INSERT INTO users(name,email,phone,password,recovery) VALUES (?,?,?,?,?)",
            (*fields, encoded, token_hash(code))
        )

    return code


def login(email, password):
    email = email.lower().strip()
    validate_email(email)

    if not 1 <= len(password) <= 128:
        raise ValueError("Enter your password.")

    with connection() as db:
        row = db.execute(
            "SELECT id,version,password FROM users WHERE LOWER(TRIM(email))=?",
            (email,)
        ).fetchone()

    try:
        verify_password(row, password)
    except ValueError:
        logging.getLogger(__name__).warning("Login rejected [%s] %s",
            "postgres" if postgres() else "sqlite",
            "account missing" if row is None else "password mismatch")
        raise
    return row["id"], row["version"]


def verify_password(row, password):
    stored = bytes.fromhex(row["password"]) if row else bytes(48)

    if not hmac.compare_digest(
        digest(password, stored[:16]), stored[16:]
    ) or not row:
        raise ValueError("We couldn’t sign you in. Check your email and password.")


def reset(email, token, password, confirm):
    encoded, code = credentials(password, confirm)

    with connection() as db:
        result = db.execute(
            """UPDATE users SET password=?, recovery=?, version=version+1
               WHERE LOWER(TRIM(email))=? AND recovery=?""",
            (encoded, token_hash(code), email.strip().lower(), token_hash(token))
        )

        if not result.rowcount:
            raise ValueError("Invalid email or recovery code.")

    return code


def update(uid, name, email, phone, password):
    fields = details(name, email, phone)

    with connection() as db:
        if not postgres():
            db.execute("BEGIN IMMEDIATE")

        row = db.execute(
            "SELECT password FROM users WHERE id=?" + (" FOR UPDATE" if postgres() else ""),
            (uid,)
        ).fetchone()

        if row is None:
            raise ValueError("Account not found. Please sign in again.")

        verify_password(row, password)

        db.execute(
            "UPDATE users SET name=?,email=?,phone=? WHERE id=?",
            (*fields, uid)
        )
