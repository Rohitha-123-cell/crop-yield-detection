"""Account screens and session guard."""
import sqlite3
import time
from datetime import date
from .ui import theme
import streamlit as st
from . import authentication as auth, database as db, sessions

state = st.session_state


def switch(mode="Login"):
    sessions.revoke(state.get("session_token"))
    state.clear()
    state.signed_out = True
    state.opened = True
    state.mode = mode


def fields(user=None):
    user = user or {}
    return (st.text_input("Full name", user.get("name", ""), max_chars=70),
            st.text_input("Email address", user.get("email", ""), max_chars=254),
            st.text_input("Phone number", user.get("phone", ""), max_chars=24))


def gate():
    sessions.sync(state)
    if "uid" in state:
        user = db.profile(state.uid)

        if (
            user is not None
            and user.get("version") == state.get("version")
            and time.time() < state.get("expires", 0)
        ):
            state.expires = time.time() + state.duration
            return user

        switch()
        st.warning("Session expired or account not found. Please sign in again.")

    mode = state.get("mode", "Login")
    theme.account_hero()
    with st.container(key="account"):
        title = "Welcome back" if mode == "Login" else mode
        description = {"Login": "Sign in to your Yield Explorer workspace.",
                       "Create account": "Start saving and comparing your crop predictions.",
                       "Reset password": "Enter the recovery code you saved at signup."}
        st.html(f'<div class="ye-title">{title}</div><div class="ye-desc">{description[mode]}</div>')
        if "code" in state:
            st.success("Success! Save this private recovery code before signing in.")
            st.code(state.code, language=None)
        try:
            if mode == "Login":
                login_screen()
            else:
                registration_screen(mode)
        except ValueError as error:
            st.error(str(error))
        except sqlite3.IntegrityError:
            st.error("That email address is already registered.")
    st.html(f'<div class="ye-copy">© {date.today().year} Yield Explorer</div>')
    st.stop()


def login_screen():
    storage = "PostgreSQL" if db.postgres() else "SQLite"
    st.caption(f"Sign-in v2 ? {storage}")
    if db.temporary_host():
        st.warning("This Render service uses temporary storage. Accounts and history may disappear after a restart or deployment.")
    empty = db.empty_accounts()
    if empty:
        st.info("No accounts exist on this installation yet. Choose Create account to get started.")
    with st.form("login", border=False):
        email = st.text_input("Email address", value=state.get("registered_email", ""), autocomplete="username", placeholder="you@example.com", max_chars=254, icon=":material/mail:")
        password = st.text_input("Password", autocomplete="current-password", placeholder="Enter your password", type="password", max_chars=128, icon=":material/lock:")
        remember = st.checkbox("Remember me", help="Extends inactivity from 30 minutes to 12 hours in this tab. Refresh keeps you signed in within this tab.")
        submit = st.form_submit_button("Login", type="primary", width="stretch")
    with st.container(horizontal=True, horizontal_alignment="distribute", key="links"):
        st.button("Forgot password?", type="tertiary", on_click=switch, args=("Reset password",))
        st.button("Create account", type="tertiary", on_click=switch, args=("Create account",))
    if submit:
        if empty and db.empty_accounts():
            st.error("This database has no accounts. Check the database connection or choose Create account.")
            return
        try:
            uid, version = auth.login(email, password)
        except ValueError as error:
            st.error(str(error))
            st.caption("Accounts are specific to this installation. If you registered here, use Forgot password? with your private recovery code. If you registered elsewhere, create an account here.")
            return
        state.clear()
        duration = 43200 if remember else 1800
        state.update(session_token=sessions.create(uid, version, duration), opened=True, uid=uid, version=version, duration=duration, expires=time.time()+duration)
        st.rerun()


def registration_screen(mode):
    signup = mode == "Create account"
    with st.form(mode, border=False):
        if signup:
            name = st.text_input("Full name", max_chars=70, icon=":material/person:")
            email = st.text_input("Email address", max_chars=254, icon=":material/mail:")
            phone = st.text_input("Phone number", max_chars=24, icon=":material/call:")
        else:
            email = st.text_input("Email address")
            token = st.text_input("Recovery code", type="password")
        password = st.text_input("Password", type="password", max_chars=128, icon=":material/lock:")
        theme.password_meter()
        confirm = st.text_input("Confirm password", type="password", max_chars=128, icon=":material/lock:")
        submit = st.form_submit_button(mode, type="primary", width="stretch")
    with st.container(horizontal=True, horizontal_alignment="center", vertical_alignment="center"):
        if signup:
            st.caption("Already have an account?")
        st.button("Back to login", type="tertiary", on_click=switch)
    if submit:
        if signup:
            code = auth.register(name, email, phone, password, confirm)
        else:
            code = auth.reset(email, token, password, confirm)
        switch()
        state.code = code
        state.registered_email = email.strip().lower()
        st.rerun()


def profile(user, count):
    st.caption(f"Member since {user['created']} UTC   ·   {count} predictions")
    with st.form("profile", clear_on_submit=True):
        values = fields(user)
        password = st.text_input("Current password", type="password")
        if st.form_submit_button("Save changes", type="primary"):
            auth.update(user["id"], *values, password)
            state.saved = True
            st.rerun()
    if state.pop("saved", False):
        st.success("Profile updated.")
