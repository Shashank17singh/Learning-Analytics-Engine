"""
Authentication utilities for managing session state.
Handles cookie-based persistence of logins.
"""

import hashlib
import json
import os
import time
import uuid
from pathlib import Path

import extra_streamlit_components as stx
import streamlit as st

import practice_session
from auth_rules import SESSION_SECONDS, session_is_active
from passwords import hash_password, legacy_hash, needs_upgrade, verify_password

__all__ = ["hash_password", "legacy_hash", "needs_upgrade", "verify_password"]


def get_admin_password():
    """Return the admin password from Streamlit secrets or the environment, if set."""
    return st.secrets.get("ADMIN_PASSWORD", os.getenv("ADMIN_PASSWORD")) or None


def _session_path(token):
    """Map a cookie token to its session file, rejecting anything but a UUID."""
    return Path(f".session_{uuid.UUID(str(token))}.json")


def get_cookie_manager():
    """Initialize and return a Streamlit cookie manager component."""
    return stx.CookieManager(key="auth_cookie_manager")


def sync_session_state():
    """Synchronize the application session state from cookies."""
    if "authenticated" not in st.session_state:
        st.session_state.authenticated = False
    if "username" not in st.session_state:
        st.session_state.username = ""
    if "user_role" not in st.session_state:
        st.session_state.user_role = ""

    token = st.context.cookies.get("session_token")
    if token:
        try:
            session_file = _session_path(token)
            if session_file.exists():
                with open(session_file, "r") as f:
                    data = json.load(f)
                if not session_is_active(data, time.time()):
                    _clear_session()
                    session_file.unlink(missing_ok=True)
                    return
                st.session_state.recovery_id = hashlib.sha256(
                    token.encode()
                ).hexdigest()
                st.session_state.authenticated = True
                st.session_state.username = data.get("username")
                st.session_state.user_role = data.get("user_role")
        except Exception:  # noqa: BLE001, S110
            pass


def login_user(username, role):
    """Authenticate a user and persist their session."""
    st.session_state.authenticated = True
    st.session_state.username = username
    st.session_state.user_role = role

    token = str(uuid.uuid4())
    st.session_state.recovery_id = hashlib.sha256(token.encode()).hexdigest()

    with open(_session_path(token), "w") as f:
        json.dump(
            {
                "username": username,
                "user_role": role,
                "expires_at": time.time() + SESSION_SECONDS,
            },
            f,
        )

    cm = get_cookie_manager()
    cm.set("session_token", token, max_age=SESSION_SECONDS)


def _clear_session():
    # Forget answers, uploaded study text and provider settings along with identity.
    practice_session.forget(st.session_state)
    st.session_state.clear()
    st.session_state.authenticated = False
    st.session_state.username = ""
    st.session_state.user_role = ""


def logout_user():
    """Terminate the user session and clear associated assessment state."""
    cm = get_cookie_manager()
    token = st.context.cookies.get("session_token") or cm.get("session_token")
    _clear_session()
    if token:
        try:
            _session_path(token).unlink(missing_ok=True)
        except ValueError:
            pass
        cm.delete("session_token")
