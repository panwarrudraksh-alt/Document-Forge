import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import ANY, Mock, patch
from uuid import uuid4

import psycopg
from streamlit.testing.v1 import AppTest

from accounts import GOOGLE_METADATA, google_subject, render_overview


def make_app(subject=None):
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=20)
    app.secrets["auth"] = {
        "client_id": "example", "client_secret": "example", "cookie_secret": "example",
        "redirect_uri": "http://localhost:8501/oauth2callback", "server_metadata_url": GOOGLE_METADATA,
    }
    app.secrets["accounts"] = {"database_url": "unused", "admin_sub": "owner"}
    if subject:
        app.user.update(is_logged_in=True, iss="https://accounts.google.com", sub=subject, exp=4102444800)
    return app


class AccountTests(unittest.TestCase):
    def setUp(self):
        factory = patch("accounts.account_store")
        self.factory = factory.start()
        self.addCleanup(factory.stop)
        self.store = self.factory.return_value
        self.store.drafts.return_value = []

    def test_only_authenticated_google_subjects(self):
        identity = dict(is_logged_in=True, iss="https://accounts.google.com", sub="user", exp=4102444800)
        self.assertEqual(google_subject(identity), "user")
        for changes in ({"is_logged_in": False}, {"iss": "other"}, {"sub": " "}, {"sub": None}, {"exp": 1}):
            self.assertIsNone(google_subject({**identity, **changes}))

    def test_partial_configuration_keeps_guest_mode(self):
        app = make_app()
        del app.secrets["auth"]["client_secret"]
        app.run()
        self.assertFalse(app.exception)
        self.assertNotIn("Sign in", app.radio(key="nav_radio").options)
        self.factory.assert_not_called()

    def test_expired_cookie_preserves_local_edits_and_hides_analytics(self):
        app = make_app("owner")
        app.user["exp"] = 1
        app.session_state["f_name"] = "Edited"
        app.run()
        self.assertNotIn("Site analytics", app.radio(key="nav_radio").options)
        app.button(key="home_account").click().run()
        self.assertEqual(app.get("download_button")[0].label, "Download draft")
        self.store.drafts.assert_not_called()
        self.store.overview.assert_not_called()

    def test_guest_download_before_sign_in_and_single_session(self):
        app = make_app()
        app.session_state["f_name"] = "Guest"
        app.run()
        app.button(key="home_account").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.get("download_button")[0].label, "Download draft")
        with patch("streamlit.login") as login:
            next(b for b in app.button if b.label == "Continue with Google").click().run()
            login.assert_called_once_with()
        self.store.visit.assert_called_once_with(ANY, None)
        self.store.drafts.assert_not_called()

    def test_save_review_and_restore_only_own_draft(self):
        app = make_app("member")
        app.session_state["f_name"] = "New"
        app.run()
        self.assertNotIn("Site analytics", app.radio(key="nav_radio").options)
        app.radio(key="nav_radio").set_value("My account").run()
        app.text_input[0].set_value("Internship")
        next(b for b in app.button if b.label == "Save to account").click().run()
        self.store.save.assert_called_once_with("member", ANY, "Internship", {"f_name": "New"})
        draft_id = uuid4()
        self.store.drafts.return_value = [(draft_id, "Earlier", datetime.now(timezone.utc))]
        self.store.load.return_value = {"f_name": "Earlier"}
        app.run()
        app.button(key=f"review_{draft_id}").click().run()
        self.store.load.assert_called_with("member", draft_id)
        app.button(key=f"open_{draft_id}").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["page"], "Builder")
        self.assertEqual(app.session_state["f_name"], "Earlier")
        self.store.visit.assert_called_once_with(ANY, "member")

    def test_analytics_require_owner_and_show_session_totals(self):
        blocked = Mock()
        render_overview(blocked, None, None)
        render_overview(blocked, "other", "owner")
        blocked.overview.assert_not_called()
        self.store.overview.return_value = ((4, 2), [(datetime.now(timezone.utc).date(), 9, 5)])
        app = make_app("owner").run()
        app.radio(key="nav_radio").set_value("Site analytics").run()
        self.assertFalse(app.exception)
        self.assertEqual([m.value for m in app.main.metric], ["4", "2", "9"])

    def test_database_outage_keeps_builder_available_without_leaking_details(self):
        self.factory.side_effect = psycopg.OperationalError("private details")
        app = make_app().run()
        app.button(key="home_account").click().run()
        self.assertNotIn("private details", app.warning[0].value)
        app.radio(key="nav_radio").set_value("Builder").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["page"], "Builder")
        self.factory.assert_called_once()
