import io
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from pypdf import PdfReader
from streamlit.testing.v1 import AppTest

from ai_utils import call_mistral
from chat_utils import chat_with_ai
from job_scraper import get_jobs, match_skills
from pdf_generator import (
    TEMPLATES,
    generate_cover_letter_pdf, generate_cv_pdf, generate_experience_letter_pdf,
    generate_proposal_pdf, generate_resume_pdf,
)


class ExportTests(unittest.TestCase):
    def test_all_document_types_preserve_literal_text(self):
        text = "Research <b> & Tools"
        cases = [
            (generate_resume_pdf, {"summary": text}),
            (generate_cv_pdf, {"publications": text}),
            (generate_cover_letter_pdf, {"cover_custom": text}),
            (generate_proposal_pdf, {"proposal_client": text}),
            (generate_experience_letter_pdf, {"exp_employee": text}),
        ]
        for template in TEMPLATES:
            for generate, data in cases:
                with self.subTest(template=template, document=generate.__name__):
                    reader = PdfReader(io.BytesIO(generate({**data, "template": template})))
                    self.assertIn(text, reader.pages[0].extract_text())

    def test_long_cv_publication_flows_across_pages(self):
        publication = "A long research title " * 800 + "final reference"
        for template in TEMPLATES:
            with self.subTest(template=template):
                pdf = generate_cv_pdf({"template": template, "publications": publication})
                reader = PdfReader(io.BytesIO(pdf))
                self.assertGreater(len(reader.pages), 1)
                self.assertIn("final reference", reader.pages[-1].extract_text())

    def test_unknown_template_uses_classic_layout(self):
        def export_text(template):
            pdf = generate_resume_pdf({"name": "Sample", "template": template})
            return PdfReader(io.BytesIO(pdf)).pages[0].extract_text()
        self.assertEqual(export_text("Retired template"), export_text("Classic"))
        self.assertNotEqual(export_text("Modern"), export_text("Classic"))


class JobTests(unittest.TestCase):
    def test_match_counts_distinct_requirements(self):
        self.assertEqual(match_skills([], ["python"]), 0)
        self.assertEqual(match_skills(["Python", " python "], ["PYTHON", "SQL"]), 50)
        self.assertEqual(match_skills(["Python"], []), 0)

    @patch("job_scraper.requests.get")
    def test_live_search_filters_before_applying_limit(self, get):
        get.return_value.json.return_value = [{}] + [{"position": "Designer"}] * 10 + [
            {"position": "Python engineer", "tags": ["Python"]}
        ]
        jobs = get_jobs("Python", "RemoteOK (live)", ["python"])
        self.assertEqual([(j["source"], j["match"]) for j in jobs], [("RemoteOK (live)", 100)])

    @patch("job_scraper.requests.get")
    def test_fallback_identifies_sample_jobs(self, get):
        get.return_value.json.return_value = []
        jobs = get_jobs("Python", "RemoteOK (live)", [])
        self.assertTrue(jobs)
        self.assertTrue(all(j["source"] == "Simulated" and j["match"] == 0 for j in jobs))


class AssistantTests(unittest.TestCase):
    @patch.dict(os.environ, {"MISTRAL_API_KEY": ""})
    @patch("ai_utils.st.secrets")
    @patch("ai_utils.requests.post")
    def test_missing_configuration_never_sends_a_request(self, post, secrets):
        secrets.get.side_effect = FileNotFoundError
        self.assertIn("Mistral API key", call_mistral("Summarize"))
        post.assert_not_called()

    @patch.dict(os.environ, {"MISTRAL_API_KEY": "test-key"})
    @patch("ai_utils.requests.post")
    def test_chat_preserves_message_roles(self, post):
        post.return_value.status_code = 200
        post.return_value.json.return_value = {"choices": [{"message": {"content": "Next reply"}}]}
        history = [{"role": "user", "content": "Earlier"}, {"role": "assistant", "content": "First reply"}]
        self.assertEqual(chat_with_ai("Follow up", history), "Next reply")
        messages = post.call_args.kwargs["json"]["messages"]
        self.assertEqual(messages[0]["role"], "system")
        self.assertEqual(messages[1:], history + [{"role": "user", "content": "Follow up"}])


class AppTests(unittest.TestCase):
    def setUp(self):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        self.app = AppTest.from_file(str(app_path), default_timeout=20).run()
        self.assertFalse(self.app.exception)

    def navigate(self, label):
        self.app.radio(key="nav_radio").set_value(label).run()
        self.assertFalse(self.app.exception)

    def click(self, label):
        next(button for button in self.app.button if button.label == label).click().run()
        self.assertFalse(self.app.exception)

    def test_profile_survives_navigation_and_supplies_resume(self):
        self.navigate("Builder")
        self.app.text_input(key="f_name").input("Sample Applicant")
        self.app.text_area(key="f_summary").input("My saved summary.")
        self.click("Save Information")
        self.navigate("Home")
        self.navigate("Resume")
        self.assertEqual(self.app.text_input(key="f_name").value, "Sample Applicant")
        self.app.radio(key="resume_template").set_value("Modern")
        self.app.selectbox(key="resume_theme").set_value("Creative Purple")
        with patch("pdf_generator.generate_resume_pdf", wraps=generate_resume_pdf) as generate:
            self.click("Generate Resume PDF")
            self.assertEqual(generate.call_args.args[0]["template"], "Modern")
            self.assertEqual(generate.call_args.args[0]["theme"], "Creative Purple")
            self.assertEqual(generate.call_args.args[0]["summary"], "My saved summary.")
        self.assertEqual(len(self.app.get("download_button")), 1)

    @patch("streamlit_pdf_viewer.pdf_viewer")
    def test_each_form_previews_its_current_document_before_export(self, viewer):
        cases = [
            ("Resume", {"f_name": "Avery Rivers"}, "Avery Rivers"),
            ("CV", {"cv_publications": "Field Guide to Moss"}, "Field Guide to Moss"),
            ("Cover Letter", {"cover_company": "Example Press", "cover_position": "Editor"}, "Example Press"),
            ("Proposal", {"prop_title": "Wetland Survey", "prop_client": "Example Park",
                          "prop_summary": "Map the ponds.", "prop_approach": "Visit the park."}, "Map the ponds."),
            ("Experience", {"exp_company": "Example Park", "exp_employee": "Avery Rivers",
                            "exp_position": "Guide", "exp_period": "May to August",
                            "exp_remarks": "Led trail walks.", "exp_issuer": "Morgan",
                            "exp_issuer_title": "Manager"}, "Led trail walks."),
        ]
        for page, fields, expected in cases:
            with self.subTest(page=page):
                self.navigate(page)
                widgets = {w.key: w for w in [*self.app.text_input, *self.app.text_area]}
                for key, value in fields.items():
                    widgets[key].input(value)
                viewer.reset_mock()
                self.app.run()
                self.assertFalse(self.app.exception)
                viewer.assert_called_once()
                pages = PdfReader(io.BytesIO(viewer.call_args.args[0])).pages
                self.assertIn(expected, " ".join(p.extract_text() for p in pages))

    @patch("streamlit_pdf_viewer.pdf_viewer")
    def test_preview_tracks_edits_and_clears_when_draft_is_invalid(self, viewer):
        self.navigate("CV")
        viewer.assert_not_called()
        self.app.text_input(key="f_name").input("Avery Rivers").run()
        original = viewer.call_args.args[0]
        self.app.text_area(key="cv_publications").input(
            "Field observations from the lake. " * 600 + "Final observation."
        ).run()
        updated = viewer.call_args.args[0]
        pages = PdfReader(io.BytesIO(updated)).pages
        self.assertNotEqual(original, updated)
        self.assertGreater(len(pages), 1)
        self.assertIn("Final observation.", " ".join(pages[-1].extract_text().split()))

        with patch("pdf_generator.generate_cv_pdf", wraps=generate_cv_pdf) as generate:
            self.click("Generate CV PDF")
            generate.assert_not_called()
            self.assertEqual(viewer.call_args.args[0], updated)
            self.assertTrue(self.app.get("download_button"))
            self.app.radio(key="cv_template").set_value("Editorial").run()
            self.app.selectbox(key="cv_theme").set_value("Creative Purple").run()
            self.assertEqual(generate.call_count, 2)
            self.assertNotEqual(viewer.call_args.args[0], updated)

        viewer.reset_mock()
        self.app.text_input(key="f_name").input(" ").run()
        viewer.assert_not_called()
        self.assertFalse(self.app.get("download_button"))

    def test_ai_outputs_can_be_applied_on_a_later_rerun(self):
        self.navigate("AI Assistant")
        with patch("ai_utils.ai_generate_summary", return_value="I improve error reporting.") as generate:
            self.click("Generate Professional Summary")
            self.click("Use This Summary")
            generate.assert_called_once()
        self.assertEqual(self.app.session_state["f_summary"], "I improve error reporting.")
        next(field for field in self.app.text_input if field.label == "Job Title").input("Engineer")
        with patch("ai_utils.ai_autofill_skills", return_value="Python, SQL, python"):
            self.click("Suggest Skills")
            self.click("Add All to My Skills")
        self.assertEqual(self.app.session_state["skills"], ["python", "sql"])
        next(field for field in self.app.text_input if field.label == "Company Name").input("Sample Co")
        next(field for field in self.app.text_input if field.label == "Position").input("Engineer")
        with patch("ai_utils.ai_generate_cover_letter", return_value="I built the reporting tool."):
            self.click("Generate Cover Letter")
            self.click("Use This Cover Letter")
        self.assertEqual(self.app.text_area(key="cover_custom").value, "I built the reporting tool.")
        self.assertEqual(self.app.text_input(key="cover_company").value, "Sample Co")

    def test_empty_experience_letter_cannot_be_downloaded(self):
        self.navigate("Experience")
        self.click("Generate Experience Letter PDF")
        self.assertTrue(self.app.error)
        self.assertFalse(self.app.get("download_button"))

    def test_required_fields_block_incomplete_letters_and_proposals(self):
        for page, button in (("Cover Letter", "Generate Cover Letter PDF"), ("Proposal", "Generate Proposal PDF")):
            with self.subTest(page=page):
                self.navigate(page)
                self.app.text_input(key="f_name").input("Sample Applicant")
                self.click(button)
                self.assertTrue(self.app.error)
                self.assertFalse(self.app.get("download_button"))


if __name__ == "__main__":
    unittest.main()
