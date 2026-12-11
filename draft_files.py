"""Portable DocForge files contain just the editable fields that produce documents."""

import json
import re
from datetime import date

from pdf_generator import TEMPLATES, THEMES


MAX_DRAFT_BYTES = 5 * 1024 * 1024
FORMAT = "document-forge-draft"
GROUPS = {
    "Profile": {
        "f_name": "Full name", "f_title": "Professional title", "f_email": "Email", "f_phone": "Phone",
        "f_loc": "Location", "f_linkedin": "LinkedIn URL", "f_company": "Company", "f_exp_role": "Role",
        "f_duration": "Duration", "f_exp_desc": "Job description", "f_add_exp": "Additional experience",
        "f_degree": "Degree", "f_inst": "Institution", "f_year": "Year", "f_projects": "Projects",
        "f_summary": "Professional summary", "f_languages": "Languages", "f_certs": "Certifications",
        "skills": "Skills",
    },
    "Resume": {
        "resume_summary": "Summary override", "resume_template": "Layout", "resume_theme": "PDF theme",
    },
    "CV": {"cv_publications": "Publications", "cv_template": "Layout", "cv_theme": "PDF theme"},
    "Cover letter": {
        "cover_company": "Company", "cover_position": "Position", "cover_recruiter": "Recruiter",
        "cover_custom": "Letter body", "cover_template": "Layout", "cover_theme": "PDF theme",
    },
    "Proposal": {
        "prop_title": "Title", "prop_client": "Client", "prop_budget": "Budget", "prop_timeline": "Timeline",
        "prop_summary": "Executive summary", "prop_approach": "Approach", "prop_template": "Layout",
        "prop_theme": "PDF theme",
    },
    "Experience letter": {
        "exp_company": "Company", "exp_employee": "Employee", "exp_position": "Position",
        "exp_period": "Employment period", "exp_remarks": "Performance remarks", "exp_issuer": "Issuer",
        "exp_issuer_title": "Issuer title", "exp_template": "Layout", "exp_theme": "PDF theme",
    },
    "Application Kit": {"kit_template": "Layout", "kit_theme": "PDF theme"},
}
FIELDS = frozenset(key for group in GROUPS.values() for key in group)


def review_fields(fields):
    for section, labels in GROUPS.items():
        for key, label in labels.items():
            if key in fields:
                value = ", ".join(fields[key]) if key == "skills" else fields[key]
                yield {"Section": section, "Field": label, "Saved value": value}


def draft_fields(state):
    """Exclude untouched design defaults, sample data, chat, and other session state."""
    result = {}
    for keys in GROUPS.values():
        for key in keys:
            value = state.get(key)
            if key.endswith("_template") and value == TEMPLATES[0]:
                continue
            if key.endswith("_theme") and value == next(iter(THEMES)):
                continue
            if isinstance(value, str) and not value.strip():
                continue
            if value:
                result[key] = list(value) if key == "skills" else value
    return result


def draft_filename(fields):
    name = re.sub(r"[^\w-]+", "_", fields.get("f_name", "")).strip("_")[:45]
    return "_".join(filter(None, ("DocForge", name, date.today().isoformat()))) + ".json"


def encode_draft(fields):
    payload = {"format": FORMAT, "version": 1, "fields": fields}
    raw = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    if len(raw) > MAX_DRAFT_BYTES:
        raise ValueError("This draft exceeds 5 MB. Shorten the document text before saving.")
    return raw


def decode_draft(raw):
    if len(raw) > MAX_DRAFT_BYTES:
        raise ValueError("Choose a draft file smaller than 5 MB.")
    try:
        payload = json.loads(raw.decode("utf-8-sig"))
    except (ValueError, RecursionError):
        raise ValueError("This file could not be read. Choose a JSON draft downloaded from Document Forge.") from None
    if not isinstance(payload, dict) or payload.get("format") != FORMAT:
        raise ValueError("Choose a draft file downloaded from Document Forge.")
    if type(payload.get("version")) is not int or payload["version"] != 1:
        raise ValueError("This draft uses an unsupported file version.")
    fields = payload.get("fields")
    if not isinstance(fields, dict) or not fields or fields.keys() - FIELDS:
        raise ValueError("This draft contains missing or unrecognized fields.")
    for key, value in fields.items():
        if key == "skills":
            if not isinstance(value, list) or not all(isinstance(s, str) and s.strip() for s in value):
                raise ValueError("The draft's skills must be a list of names.")
            if len(set(value)) != len(value):
                raise ValueError("The draft contains duplicate skills.")
        elif not isinstance(value, str):
            raise ValueError("A document field in this draft has an invalid value.")
        elif key.endswith("_template") and value not in TEMPLATES:
            raise ValueError("This draft contains an unavailable layout.")
        elif key.endswith("_theme") and value not in THEMES:
            raise ValueError("This draft contains an unavailable PDF theme.")
    try:
        json.dumps(fields, ensure_ascii=False).encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError("This draft contains unreadable text.") from None
    if not draft_fields(fields):
        raise ValueError("This draft is empty.")
    return fields


def replace_draft(state, fields):
    """Apply an already validated file as a replacement, including omitted fields."""
    for key in FIELDS:
        state.pop(key, None)
    state.update(fields)
    state.setdefault("skills", [])
    for key in ("pdf_draft", "application_kit_draft", "pending_improve_exp", "pending_improve_summary"):
        state.pop(key, None)
    state["kit_sample"] = False
