"""Optional Google accounts and private draft storage for the Streamlit app."""

from datetime import timezone
from time import monotonic, time
from uuid import uuid4

import psycopg
import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError

from account_store import AccountStore
from draft_files import draft_fields, replace_draft, review_fields


GOOGLE_METADATA = "https://accounts.google.com/.well-known/openid-configuration"


def google_subject(user):
    if not user.get("is_logged_in") or user.get("iss") not in ("https://accounts.google.com", "accounts.google.com"):
        return None
    expiry = user.get("exp")
    if not isinstance(expiry, (float, int)) or expiry <= time():
        return None
    subject = user.get("sub")
    return subject if isinstance(subject, str) and subject.strip() else None


def configuration():
    try:
        auth = st.secrets.get("auth", {})
        accounts = st.secrets.get("accounts", {})
    except (FileNotFoundError, StreamlitSecretNotFoundError):
        return None
    if auth.get("server_metadata_url") != GOOGLE_METADATA:
        return None
    if not all(auth.get(key) for key in ("redirect_uri", "cookie_secret", "client_id", "client_secret")):
        return None
    return accounts if accounts.get("database_url") else None


@st.cache_resource(show_spinner=False)
def account_store(database_url):
    store = AccountStore(database_url)
    store.initialize()
    return store


def connect_account(settings, subject):
    session = st.session_state
    if session.get("retry_after", 0) > monotonic():
        return None
    if "visit_id" not in session:
        session.visit_id = uuid4()
    try:
        store = account_store(settings["database_url"])
        if not session.get("visit_recorded"):
            store.visit(session.visit_id, subject)
            session.visit_recorded = True
    except psycopg.Error:
        session.retry_after = monotonic() + 60
        return None
    return store


def render_login(download):
    st.header("Keep your drafts across devices")
    st.write("Sign in with Google to create a Document Forge account or return to your saved work.")
    st.caption("We store your Google account ID and sign-in dates. Drafts are stored when you choose Save to account.")
    fields = draft_fields(st.session_state)
    if fields:
        st.warning("Signing in starts a new session. Download your current draft first so you can restore it after signing in.")
        download(fields, "")
    if st.button("Continue with Google", type="primary", width="stretch"):
        st.login()
    if st.button("Continue as guest", width="stretch"):
        st.session_state.page = "Home"
        st.rerun()


def saved_drafts(store, subject):
    fields = draft_fields(st.session_state)
    if fields:
        with st.form("cloud_save", clear_on_submit=True):
            name = st.text_input("Draft name", max_chars=100, placeholder="Summer internship")
            st.caption("Saves a new copy of your profile, document text, skills, and design choices. Limit of 30 drafts or 10 MB total.")
            if st.form_submit_button("Save to account", type="primary"):
                store.save(subject, uuid4(), name, fields)
                st.success("Draft saved to your account.")

    drafts = store.drafts(subject)
    st.subheader("Saved drafts")
    if not drafts:
        st.write("No saved drafts yet. Fill in Builder, then return here to save a copy.")
        return

    for draft_id, title, saved_at in drafts:
        with st.container(border=True):
            st.text(title)
            st.caption(saved_at.astimezone(timezone.utc).strftime("%d %b %Y, %H:%M UTC"))
            if st.button("Review draft", key=f"review_{draft_id}"):
                st.session_state.selected_cloud_draft = draft_id
            if st.session_state.get("selected_cloud_draft") != draft_id:
                continue
            incoming = store.load(subject, draft_id)
            st.dataframe(list(review_fields(incoming)), hide_index=True, width="stretch")
            if fields:
                st.warning("Opening this draft replaces your current edits. Save a copy first to keep them.")
            if st.button("Open in Builder", key=f"open_{draft_id}", type="primary"):
                replace_draft(st.session_state, incoming)
                st.session_state.page = "Builder"
                st.session_state.pop("selected_cloud_draft", None)
                st.rerun()
            with st.expander("Remove this draft"):
                st.write("This permanently deletes the saved copy.")
                if st.button("Delete this draft", key=f"delete_{draft_id}"):
                    store.delete(subject, draft_id)
                    st.session_state.pop("selected_cloud_draft", None)
                    st.rerun()


def render_account(store, subject):
    st.title("My account")
    st.text(st.user.get("name") or "Google account")
    st.caption("Signing out starts a new session. Save your edits first.")
    if st.button("Sign out"):
        st.logout()
    with st.expander("Account settings"):
        st.write("Your account ID")
        st.code(subject, language=None)
        confirmed = st.checkbox("Permanently delete my Document Forge account and all my saved drafts")
        if st.button("Delete account", disabled=not confirmed) and confirmed:
            store.delete_account(subject)
            st.logout()
    saved_drafts(store, subject)


def render_overview(store, subject, owner):
    if not subject or subject != owner:
        return
    st.title("Site analytics")
    totals, traffic = store.overview()
    total, active, sessions = st.columns(3)
    total.metric("Registered accounts", totals[0])
    active.metric("Active accounts · 30 days", totals[1])
    sessions.metric("Sessions · 30 days", sum(row[1] for row in traffic))
    st.caption("Each new Streamlit session counts once. Reloads and sign-ins can start new sessions for the same person. Dates use UTC.")
    if traffic:
        st.bar_chart(
            [{"Date": day, "Guest": count - signed, "Signed in": signed} for day, count, signed in traffic],
            x="Date", y=["Guest", "Signed in"], stack=True,
        )
    st.link_button("Open Streamlit workspace for viewer counts", "https://share.streamlit.io/")


def render_account_page(page, store, subject, owner, download):
    try:
        if not store:
            st.warning("Cloud storage is unavailable. You can still edit documents and use Draft files.")
            if st.button("Retry connection"):
                st.session_state.pop("retry_after", None)
                st.rerun()
            if subject and st.button("Sign out"):
                st.logout()
        elif page == "Analytics":
            render_overview(store, subject, owner)
        elif subject:
            render_account(store, subject)
        elif st.user.get("is_logged_in"):
            st.warning("Your Google session has expired or could not be verified. Download any edits, then sign out and sign in again.")
            fields = draft_fields(st.session_state)
            if fields:
                download(fields, "")
            if st.button("Sign out"):
                st.logout()
        else:
            render_login(download)
    except psycopg.Error:
        st.error("Cloud storage is unavailable. Keep your edits with Download draft and try again later.")
    except ValueError as error:
        st.error(str(error))
