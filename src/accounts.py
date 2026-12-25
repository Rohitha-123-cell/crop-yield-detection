"""Account screens and session guard."""
import sqlite3
import time
from datetime import date
from .ui import theme
import streamlit as st
from . import authentication as auth, database as db, sessions, supa

state = st.session_state


def switch(mode="Login"):
    if state.get("cloud"):
        supa.logout()
    elif state.get("session_token"):
        sessions.revoke(state.session_token)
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
    cloud = supa.config()
    if cloud:
        current = supa.restore()
        if current:
            return current
    else:
        sessions.sync(state)
    if not cloud and "uid" in state:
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
        description = {"Login": "Sign in to save your work or try the demo.",
                       "Create account": "Start saving and comparing your crop predictions.",
                       "Reset password": "Enter the recovery code you saved at signup."}
        if cloud and mode == "Reset password":
            description[mode] = "Request an email code, then enter it with your new password."
        if state.get("notice"):
            st.success(state.pop("notice"))
        st.html(f'<div class="ye-title">{title}</div><div class="ye-desc">{description[mode]}</div>')
        if "code" in state:
            st.success("Success! Save this private recovery code before signing in.")
            st.code(state.code, language=None)
        try:
            if mode == "Login":
                login_screen()
            elif cloud:
                supa.registration(mode, switch)
            else:
                registration_screen(mode)
        except ValueError as error:
            st.error(str(error))
        except sqlite3.IntegrityError:
            st.error("That email address is already registered.")
    st.html(f'<div class="ye-copy">© {date.today().year} Yield Explorer</div>')
    st.stop()


def start_demo():
    state.clear()
    state.demo = db.new_demo()
    state.opened = True


def demo_button():
    st.button("Try demo", on_click=start_demo, width="stretch", key="try_demo")


def login_screen():
    cloud = supa.config()
    with st.form("login", border=False, clear_on_submit=bool(cloud)):
        email = st.text_input("Email address", value=state.get("registered_email", ""), autocomplete="username", placeholder="you@example.com", max_chars=254, icon=":material/mail:")
        password = st.text_input("Password", autocomplete="current-password", placeholder="Enter your password", type="password", max_chars=128, icon=":material/lock:")
        remember = not cloud and st.checkbox("Remember me", help="Extends inactivity from 30 minutes to 12 hours in this tab. Refresh keeps you signed in within this tab.")
        submit = st.form_submit_button("Login", type="primary", width="stretch")
    with st.container(horizontal=True, horizontal_alignment="distribute", key="links"):
        st.button("Forgot password?", type="tertiary", on_click=switch, args=("Reset password",))
        st.button("Create account", type="tertiary", on_click=switch, args=("Create account",))
    demo_button()
    if submit:
        try:
            if cloud:
                return supa.login(email, password)
            uid, version = auth.login(email, password)
        except ValueError as error:
            if cloud:
                st.error(str(error))
            elif db.empty_accounts():
                st.error("This site has no saved accounts. We couldn't check your password.")
                st.caption(f"Account storage ? {db.storage_status()}. If you already signed up, the site may have switched storage or lost its data.")
            else:
                st.error(str(error))
                st.caption("Forgot your password? Use your private recovery code to reset it.")
            return
        state.clear()
        duration = 43200 if remember else 1800
        state.update(session_token=sessions.create(uid, version, duration), opened=True, uid=uid, version=version, duration=duration, expires=time.time()+duration)
        st.rerun()


def registration_screen(mode):
    signup = mode == "Create account"
    if signup and db.temporary_host():
        st.warning("This site uses temporary storage. A restart or update can erase your account and history.")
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
    if state.get("demo"):
        st.info("Log out of the demo and create an account to keep your work.")
        return
    st.caption(f"Member since {user['created']} UTC   ·   {count} predictions")
    with st.form("profile", clear_on_submit=True):
        values = fields(user)
        password = st.text_input("Current password", type="password")
        if st.form_submit_button("Save changes", type="primary"):
            if state.get("cloud"):
                supa.update_profile(user, values, password)
            else:
                auth.update(user["id"], *values, password)
            state.saved = True
            st.rerun()
    if state.get("notice"):
        st.info(state.pop("notice"))
    if state.pop("saved", False):
        st.success("Profile updated.")
