"""Per-browser Supabase Auth and RLS-scoped storage. No global SDK clients."""
import logging
import os
from urllib.parse import urlsplit

import streamlit as st
from supabase import ClientOptions, create_client
from supabase_auth.errors import AuthApiError
from .database import StorageError


def config():
    def setting(key):
        if key in os.environ:
            return os.environ[key].strip()
        try:
            return str(st.secrets.get(key, "")).strip()
        except FileNotFoundError:
            return ""
    url, key = setting("SUPABASE_URL"), setting("SUPABASE_ANON_KEY")
    if not url and not key and not os.getenv("RENDER"):
        return None
    url = url.rstrip("/").removesuffix("/rest/v1")
    parts = urlsplit(url)
    if (parts.scheme != "https" or not parts.hostname or parts.path or parts.query
            or parts.fragment or parts.username or not key or key.startswith("sb_secret_")):
        raise StorageError()
    if not key.startswith("sb_publishable_"):
        import jwt
        try:
            # Local config check only. Authorization is enforced by Supabase.
            claims = jwt.decode(key, options={"verify_signature": False})
            if claims.get("role") != "anon" or (claims.get("ref") and parts.hostname.endswith(".supabase.co") and parts.hostname.split(".")[0] != claims["ref"]):
                raise StorageError()
        except jwt.PyJWTError:
            raise StorageError() from None
    return url, key


def client(settings):
    return create_client(*settings, options=ClientOptions(
        persist_session=False, auto_refresh_token=False, flow_type="implicit",
        postgrest_client_timeout=15, postgrest_client_retry=False))


def call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except AuthApiError as exc:
        messages = {
            "invalid_credentials": "Check your email and password. Old local accounts need Supabase registration.",
            "email_not_confirmed": "Confirm your email before signing in.",
            "otp_expired": "That code is invalid or expired. Request another email.",
            "weak_password": "Choose a stronger password.",
            "user_already_exists": "Try logging in or resetting your password.",
            "over_email_send_rate_limit": "Please wait before requesting another email.",
        }
        raise ValueError(messages.get(exc.code, "Supabase could not complete this request. Check your details and try again.")) from None
    except Exception as exc:
        logging.warning("Supabase request failed (%s)", type(exc).__name__)
        raise StorageError() from None


def logout():
    sdk = st.session_state.get("cloud")
    if sdk:
        try:
            sdk.auth.sign_out({"scope":"local"})
        except Exception:
            logging.warning("Remote logout unavailable. Clearing local session.")


def restore():
    state = st.session_state
    if "cloud" not in state:
        return None
    sdk = state.cloud
    try:
        session = call(sdk.auth.get_session)
    except ValueError:
        session = None
    if not session or str(session.user.id) != state.uid:
        state.clear()
        st.warning("Session expired. Please sign in again.")
        return None
    from . import database as db
    db.bind_cloud(sdk, state.uid)
    rows = call(lambda: sdk.table("profiles").select("*").eq("id",state.uid).execute().data)
    if not rows:
        raise StorageError()
    user = rows[0]
    user["created"] = user["created_at"][:19].replace("T"," ")
    user["name"] = user["name"].strip() or "Member"
    return user


def login(email, password):
    sdk = client(config())
    result = call(sdk.auth.sign_in_with_password, {"email":email.strip().lower(),"password":password})
    if not result.session or not result.user:
        raise ValueError("Confirm your email and sign in again.")
    st.session_state.clear()
    st.session_state.update(cloud=sdk, uid=str(result.user.id), opened=True)
    st.rerun()


def registration(mode, switch):
    from . import authentication as auth
    from .ui import theme
    signup = mode == "Create account"
    with st.form("cloud_"+mode, border=False, clear_on_submit=True):
        email = st.text_input("Email address", value=st.session_state.get("registered_email","")).strip().lower()
        if signup:
            name = st.text_input("Full name")
            phone = st.text_input("Phone number")
        else:
            send = st.form_submit_button("Email me a reset code")
            token = st.text_input("Email code", type="password")
        password = st.text_input("Password", type="password", max_chars=128)
        theme.password_meter()
        confirm = st.text_input("Confirm password", type="password", max_chars=128)
        submit = st.form_submit_button(mode, type="primary", width="stretch")
    st.button("Back to login", on_click=switch)
    if not submit and (signup or not send):
        return
    auth.validate_email(email)
    sdk = client(config())
    if not signup and send:
        call(sdk.auth.reset_password_for_email, email)
        st.session_state.registered_email = email
        st.success("If registered, check your email for a reset code. Enter it below with your email and new password.")
        return
    if password != confirm or len(password)<12 or not all(any(f(c) for c in password) for f in (str.islower,str.isupper,str.isdigit)):
        raise ValueError("Use matching passwords with 12+ characters, uppercase, lowercase and a digit.")
    if signup:
        name,email,phone = auth.details(name,email,phone)
        result = call(sdk.auth.sign_up, {"email":email,"password":password,
                      "options":{"data":{"name":name,"phone":phone}}})
        if result.session:
            call(sdk.auth.sign_out, {"scope":"local"})
        message = "Check your inbox for a confirmation link, then sign in. Already registered? Use Forgot password."
    else:
        verified = call(sdk.auth.verify_otp, {"email":email,"token":token.strip(),"type":"recovery"})
        if not verified.session:
            raise ValueError("Request another reset code.")
        try:
            call(sdk.auth.update_user, {"password":password})
        finally:
            call(sdk.auth.sign_out)
        message = "Password updated. Sign in with your new password."
    switch()
    st.session_state.update(registered_email=email, notice=message)
    st.rerun()


def update_profile(user, values, password):
    from .authentication import details
    name,email,phone = details(*values)
    sdk = client(config())
    result = call(sdk.auth.sign_in_with_password, {"email":user["email"],"password":password})
    if str(result.user.id) != user["id"]:
        raise ValueError("Please sign in again.")
    try:
        change = {"data":{"name":name,"phone":phone}}
        if email != user["email"]:
            change["email"] = email
        call(sdk.auth.update_user, change)
    finally:
        call(sdk.auth.sign_out, {"scope":"local"})
    if email != user["email"]:
        st.session_state.notice = "Check your inbox to confirm your email change."

