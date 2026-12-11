from dataclasses import dataclass
from io import BytesIO
import re
from zipfile import ZIP_DEFLATED, ZipFile

from pdf_generator import generate_cover_letter_pdf, generate_resume_pdf


# Fictional example used only when the visitor selects the sample application.
SAMPLE_APPLICATION = {
    "name": "Nila Rao",
    "title": "Environmental data analyst",
    "email": "nila@example.com",
    "location": "Pune, India",
    "summary": "Environmental science graduate who turns field measurements into maps and reports that local teams can use.",
    "skills": ["Python", "SQL", "QGIS", "Data visualization"],
    "degree": "B.Sc. Environmental Science",
    "institution": "Riverbend College",
    "year": "2025",
    "role": "Field data volunteer",
    "company": "Riverbend Watershed Club",
    "duration": "2024 - 2025",
    "exp_desc": "Cleaned readings from 12 sampling stations and flagged missing measurements before each field visit.",
    "projects": "Streamwatch Atlas: mapped a year of stream readings and documented the sampling method for new volunteers.",
    "cover_company": "Rainline Labs",
    "cover_position": "Water Data Analyst",
    "cover_recruiter": "Alex Chen",
    "cover_custom": (
        "At the Riverbend Watershed Club, I turned field notes from 12 sampling stations into a dataset our volunteers "
        "could use to plan their next visit. I would like to bring that same care to the Water Data Analyst role at Rainline Labs.\n\n"
        "For my Streamwatch Atlas project, I used QGIS to map seasonal changes and wrote a short guide so the next "
        "volunteer could repeat the analysis. I would welcome the chance to show you the atlas and hear how your team works with field crews."
    ),
}


@dataclass(frozen=True)
class ApplicationKit:
    resume: bytes
    cover_letter: bytes
    archive: bytes
    filename: str


def _filename_part(value):
    return re.sub(r"[^\w-]+", "_", value).strip("_")[:48] or "Application"


def build_application_kit(data):
    resume = generate_resume_pdf(data)
    letter = generate_cover_letter_pdf(data)
    applicant = _filename_part(data["name"])
    company = _filename_part(data["cover_company"])
    buffer = BytesIO()
    with ZipFile(buffer, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr(f"Resume_{applicant}.pdf", resume)
        archive.writestr(f"Cover_Letter_{applicant}.pdf", letter)
    return ApplicationKit(resume, letter, buffer.getvalue(), f"Application_{applicant}_{company}.zip")
