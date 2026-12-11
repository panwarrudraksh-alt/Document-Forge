import io
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from pypdf import PdfReader
from streamlit.testing.v1 import AppTest

from application_kit import SAMPLE_APPLICATION, build_application_kit
from pdf_generator import TEMPLATES


class ApplicationKitTests(unittest.TestCase):
    def test_each_layout_packages_the_exact_preview_files(self):
        for template in TEMPLATES:
            with self.subTest(template=template):
                data = {**SAMPLE_APPLICATION, "name": "Nila / Rao", "template": template}
                kit = build_application_kit(data)
                with ZipFile(io.BytesIO(kit.archive)) as archive:
                    self.assertEqual(archive.namelist(), ["Resume_Nila_Rao.pdf", "Cover_Letter_Nila_Rao.pdf"])
                    self.assertEqual(archive.read("Resume_Nila_Rao.pdf"), kit.resume)
                    self.assertEqual(archive.read("Cover_Letter_Nila_Rao.pdf"), kit.cover_letter)
                self.assertEqual(kit.filename, "Application_Nila_Rao_Rainline_Labs.zip")
                resume = PdfReader(io.BytesIO(kit.resume)).pages[0].extract_text()
                letter = PdfReader(io.BytesIO(kit.cover_letter)).pages[0].extract_text()
                self.assertIn("Riverbend", resume)
                self.assertIn("Rainline Labs", letter)

    @patch("streamlit_pdf_viewer.pdf_viewer")
    def test_sample_personal_edits_and_navigation(self, viewer):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=20).run()
        app.button(key="doc_tile_ApplicationKit").click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.get("download_button"))
        app.text_input(key="f_name").input("Sam Lee")
        app.text_input(key="cover_company").input("Example Studio")
        app.text_input(key="cover_position").input("Designer")
        app.text_area(key="resume_summary").input("I design exhibition posters.").run()
        personal_resume = viewer.call_args.args[0]
        self.assertIn("exhibition posters", PdfReader(io.BytesIO(personal_resume)).pages[0].extract_text())
        app.radio(key="kit_preview").set_value("Cover letter").run()
        self.assertIn("Example Studio", PdfReader(io.BytesIO(viewer.call_args.args[0])).pages[0].extract_text())

        app.toggle(key="kit_sample").set_value(True).run()
        self.assertEqual(app.get("download_button")[0].label, "Download sample kit (ZIP)")
        self.assertIn("Rainline Labs", PdfReader(io.BytesIO(viewer.call_args.args[0])).pages[0].extract_text())
        app.radio(key="nav_radio").set_value("Home").run()
        app.radio(key="nav_radio").set_value("Application Kit").run()
        app.toggle(key="kit_sample").set_value(False).run()
        self.assertFalse(app.exception)
        self.assertEqual(app.text_input(key="f_name").value, "Sam Lee")
        self.assertEqual(app.text_input(key="cover_company").value, "Example Studio")
        self.assertEqual(app.text_area(key="resume_summary").value, "I design exhibition posters.")
        self.assertEqual(app.get("download_button")[0].label, "Download application kit (ZIP)")

        app.text_input(key="cover_company").input("Another Studio").run()
        self.assertIn("Another Studio", PdfReader(io.BytesIO(viewer.call_args.args[0])).pages[0].extract_text())
        viewer.reset_mock()
        app.text_input(key="cover_position").input(" ").run()
        viewer.assert_not_called()
        self.assertFalse(app.get("download_button"))
        self.assertNotIn("application_kit_draft", app.session_state)
