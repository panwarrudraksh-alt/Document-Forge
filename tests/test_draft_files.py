import json
import unittest

from draft_files import (
    FIELDS, FORMAT, MAX_DRAFT_BYTES, decode_draft, draft_fields, draft_filename, encode_draft,
    replace_draft, review_fields,
)


class DraftFileTests(unittest.TestCase):
    def test_every_document_field_survives_a_round_trip(self):
        fields = {key: "Deuxième ligne\nΔ" for key in FIELDS}
        fields["skills"] = ["SQL", "Cartografía"]
        fields.update({key: "Editorial" for key in fields if key.endswith("_template")})
        fields.update({key: "Creative Purple" for key in fields if key.endswith("_theme")})
        state = {**fields, "chat_messages": ["Private conversation"], "kit_sample": True, "nav_radio": "Home"}
        raw = encode_draft(draft_fields(state))
        self.assertEqual(decode_draft(raw), fields)
        self.assertEqual(len(list(review_fields(fields))), len(fields))
        self.assertNotIn(b"Private conversation", raw)
        self.assertNotIn(b"kit_sample", raw)

    def test_blank_profiles_and_default_designs_have_no_draft(self):
        self.assertEqual(draft_fields({"f_name": " ", "skills": [], "kit_template": "Classic",
                                       "resume_theme": "Classic Green", "kit_sample": True}), {})

    def test_invalid_files_fail_before_replacement(self):
        invalid = [b"broken", b"[]", b"x" * (MAX_DRAFT_BYTES + 1), b'{"format":"other"}']
        for fields in ({}, {"page": "Admin"}, {"f_name": 123}, {"skills": ["SQL", "SQL"]},
                       {"skills": [False]}, {"skills": []}, {"cv_template": "Missing"},
                       {"kit_theme": "Missing"}, {"f_name": "\udcff"}):
            invalid.append(json.dumps({"format": FORMAT, "version": 1, "fields": fields}).encode())
        for version in (2, True):
            invalid.append(json.dumps({"format": FORMAT, "version": version, "fields": {"f_name": "Lee"}}).encode())
        for i, raw in enumerate(invalid):
            with self.subTest(case=i), self.assertRaises(ValueError):
                decode_draft(raw)

    def test_restore_replaces_omitted_fields_and_preserves_unrelated_state(self):
        state = {"f_name": "Old", "skills": ["SQL"], "prop_client": "Previous client",
                 "resume_theme": "Creative Purple", "kit_sample": True, "pdf_draft": b"old",
                 "application_kit_draft": b"old", "pending_improve_exp": "Previous text",
                 "chat_messages": [], "ui_theme": "dark"}
        content = {"f_name": "New / Name", "cover_position": "Analyst"}
        replace_draft(state, decode_draft(encode_draft(content)))
        self.assertEqual(draft_fields(state), content)
        self.assertEqual(state["skills"], [])
        self.assertFalse(state["kit_sample"])
        self.assertNotIn("pdf_draft", state)
        self.assertNotIn("application_kit_draft", state)
        self.assertNotIn("pending_improve_exp", state)
        self.assertEqual(state["ui_theme"], "dark")
        self.assertIn("chat_messages", state)
        self.assertTrue(draft_filename(content).startswith("DocForge_New_Name_"))
