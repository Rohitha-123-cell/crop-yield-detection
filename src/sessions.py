"""Refresh-safe tab authentication. SQLite stores only a digest of each token."""
import secrets
import time
import streamlit as st
from .database import connection
from .authentication import token_hash

bridge = st.components.v2.component("agrivision_session", js="""
export default function({data, setTriggerValue}) {
  const key = 'agrivision.tab.v1';
  try {
    if (data.action === 'save') sessionStorage.setItem(key, data.token);
    if (data.action === 'clear') sessionStorage.removeItem(key);
    if (data.action === 'read') {
      const token = sessionStorage.getItem(key);
      if (token) setTriggerValue('resume', token);
    }
  } catch (_) { /* Storage disabled: keep using the current Streamlit session. */ }
}
""")


def create(uid, version, duration):
    token = secrets.token_urlsafe(32)
    now = time.time()
    with connection() as db:
        db.execute("DELETE FROM login_sessions WHERE expires<=?", (now,))
        db.execute("INSERT INTO login_sessions VALUES(?,?,?,?,?)",
                   (token_hash(token), uid, version, duration, now + duration))
    return token


def resume(token):
    if not isinstance(token, str) or len(token) != 43:
        return None
    with connection() as db:
        row = db.execute("""SELECT s.user_id AS uid, s.version, s.duration, s.expires
            FROM login_sessions s JOIN users u ON u.id=s.user_id AND s.version=u.version
            WHERE s.digest=? AND s.expires>?""", (token_hash(token), time.time())).fetchone()
        return dict(row) if row else None


def revoke(token):
    if token:
        with connection() as db:
            db.execute("DELETE FROM login_sessions WHERE digest=?", (token_hash(token),))


def sync(state):
    token = state.get("session_token")
    action = "save" if token else "clear" if state.get("signed_out") else "read"
    event = bridge(data={"action":action, "token":token}, key="tab_session",
                   on_resume_change=lambda: None)
    if action == "read" and event.resume:
        session = resume(event.resume)
        if session:
            state.update(**session, session_token=event.resume, opened=True)
            st.rerun()
        state.signed_out = True
        st.rerun()
    if token:
        with connection() as db:
            expires = time.time() + state.duration
            updated = db.execute("""UPDATE login_sessions SET expires=?
                WHERE digest=? AND user_id=? AND version=? AND expires>?""",
                (expires, token_hash(token), state.uid, state.version, time.time()))
            state.expires = expires if updated.rowcount else 0
