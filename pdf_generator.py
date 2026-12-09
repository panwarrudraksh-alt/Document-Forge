"""
pdf_generator.py – ResumeForge Pro
Uses canvas for reliable header background.
"""

import io
from datetime import datetime
from xml.sax.saxutils import escape
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Flowable
)
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT
from reportlab.pdfgen import canvas

# ── Themes ────────────────────────────────────────────────────────────────────
THEMES = {
    "Classic Green": {"primary": "#1D9E75", "light": "#E1F5EE", "dark": "#085041"},
    "Corporate Blue": {"primary": "#185FA5", "light": "#E6F1FB", "dark": "#042C53"},
    "Creative Purple": {"primary": "#533AB7", "light": "#EEEDFE", "dark": "#26215C"},
}

def _hex(h):
    h = h.lstrip("#")
    return colors.Color(int(h[0:2],16)/255, int(h[2:4],16)/255, int(h[4:6],16)/255)

PAGE_W, PAGE_H = A4
LM, RM, TM, BM = 15*mm, 15*mm, 10*mm, 15*mm
BODY_W = PAGE_W - LM - RM

def _style(name, font="Helvetica", size=10, color="#111111", leading=None, align=TA_LEFT, sb=0, sa=0):
    return ParagraphStyle(
        name,
        fontName=font,
        fontSize=size,
        textColor=_hex(color) if isinstance(color, str) else color,
        leading=leading or size * 1.4,
        alignment=align,
        spaceBefore=sb,
        spaceAfter=sa,
    )

# ── CUSTOM HEADER FLOWABLE ──────────────────────────────────────────────────
class HeaderBackground(Flowable):
    """A flowable that draws a colored rectangle and then renders name/title/contact."""
    def __init__(self, name, title, contact, color):
        Flowable.__init__(self)
        self.name = name
        self.title = title
        self.contact = contact
        self.color = color
        self.width = BODY_W
        self.height = 60 * mm  # fixed height

    def wrap(self, availWidth, availHeight):
        return (self.width, self.height)

    def draw(self):
        c = self.canv
        # Draw background
        c.setFillColor(self.color)
        c.rect(0, 0, self.width, self.height, stroke=0, fill=1)
        # Draw text
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 22)
        c.drawCentredString(self.width/2, self.height - 18*mm, self.name)
        if self.title:
            c.setFont("Helvetica", 12)
            c.drawCentredString(self.width/2, self.height - 32*mm, self.title)
        if self.contact:
            c.setFont("Helvetica", 9)
            c.drawCentredString(self.width/2, self.height - 44*mm, self.contact)

# ── RESUME GENERATOR ─────────────────────────────────────────────────────────
def _plain_paragraph(text, style):
    """Render form input literally while preserving the user's line breaks."""
    return Paragraph("<br/>".join(escape(text).splitlines()), style)


def generate_resume_pdf(data):
    return _profile_pdf(data)


def _profile_pdf(data, publications=""):
    buf = io.BytesIO()
    theme = THEMES.get(data.get("theme", "Classic Green"), THEMES["Classic Green"])
    PRIMARY = _hex(theme["primary"])
    LIGHT = _hex(theme["light"])
    DARK = _hex(theme["dark"])

    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=LM, rightMargin=RM,
        topMargin=TM, bottomMargin=BM,
    )

    story = []

    # ── HEADER ──
    name = data.get("name", "").strip()
    if not name:
        name = "Your Name (fill in Builder)"
    title = data.get("title", "").strip()
    email = data.get("email", "").strip()
    phone = data.get("phone", "").strip()
    location = data.get("location", "").strip()
    linkedin = data.get("linkedin", "").strip()

    contact_parts = [p for p in [email, phone, location, linkedin] if p]
    contact = " · ".join(contact_parts)

    # Use custom header
    story.append(HeaderBackground(name, title, contact, PRIMARY))
    story.append(Spacer(1, 6*mm))

    # ── Professional Summary ──
    summary = data.get("summary", "").strip()
    if summary:
        story.append(Paragraph("PROFESSIONAL SUMMARY", _style("Sec", "Helvetica-Bold", 10, PRIMARY, 12, sb=6, sa=2)))
        story.append(_plain_paragraph(summary, _style("Summary", size=9.5, color="#333333", leading=14, sa=8)))
        story.append(Spacer(1, 3*mm))

    # ── Two Column Layout ──
    left_w = 55 * mm
    right_w = BODY_W - left_w - 8 * mm

    left_items = []
    right_items = []

    # ── Left Column ──
    # Skills
    skills = [s.strip() for s in (data.get("skills") or []) if s and s.strip()]
    if skills:
        left_items.append(("SEC", "SKILLS"))
        for sk in skills:
            left_items.append(("SKILL", sk.title()))
            left_items.append(("SPACER", 2))

    # Education
    degree = (data.get("degree", "") or "").strip()
    institution = (data.get("institution", "") or "").strip()
    year = (data.get("year", "") or "").strip()
    if degree or institution or year:
        left_items.append(("SPACER", 10))
        left_items.append(("SEC", "EDUCATION"))
        if degree:
            left_items.append(("BOLD", degree))
        inst_line = " · ".join(filter(None, [institution, year]))
        if inst_line:
            left_items.append(("MUTED", inst_line))

    # Languages
    languages = (data.get("languages", "") or "").strip()
    if languages:
        left_items.append(("SPACER", 10))
        left_items.append(("SEC", "LANGUAGES"))
        left_items.append(("MUTED", languages))

    # ── Right Column ──
    # Work Experience
    role = (data.get("role", "") or "").strip()
    company = (data.get("company", "") or "").strip()
    duration = (data.get("duration", "") or "").strip()
    exp_desc = (data.get("exp_desc", "") or "").strip()

    if role or company or duration or exp_desc:
        right_items.append(("SEC", "EXPERIENCE"))
        if role:
            right_items.append(("BOLD", role))
        co_line = " · ".join(filter(None, [company, duration]))
        if co_line:
            right_items.append(("MUTED", co_line))
        if exp_desc:
            right_items.append(("SPACER", 3))
            for line in exp_desc.split('\n'):
                if line.strip():
                    right_items.append(("BODY", line.strip()))

    # Projects
    projects = (data.get("projects", "") or "").strip()
    if projects:
        right_items.append(("SPACER", 10))
        right_items.append(("SEC", "PROJECTS"))
        for line in projects.split('\n'):
            if line.strip():
                right_items.append(("BODY", line.strip()))

    # Additional Experience
    add_exp = (data.get("add_exp", "") or "").strip()
    if add_exp:
        right_items.append(("SPACER", 10))
        right_items.append(("SEC", "ADDITIONAL EXPERIENCE"))
        for line in add_exp.split('\n'):
            if line.strip():
                right_items.append(("BODY", line.strip()))

    if publications.strip():
        right_items.append(("SPACER", 10))
        right_items.append(("SEC", "PUBLICATIONS"))
        right_items.extend(("BODY", line.strip()) for line in publications.splitlines() if line.strip())

    # ── Convert items to flowables ──
    def to_flowable(kind, val, col_w):
        if kind == "SPACER":
            return Spacer(1, float(val))
        elif kind == "SEC":
            return Paragraph(val.upper(), _style("Sec", "Helvetica-Bold", 8.5, PRIMARY, 11, sb=4, sa=2))
        elif kind == "BOLD":
            return _plain_paragraph(val, _style("Bold", "Helvetica-Bold", 10, "#0f0f0f", 13))
        elif kind == "MUTED":
            return _plain_paragraph(val, _style("Muted", size=8.5, color="#666666", leading=11))
        elif kind == "BODY":
            return _plain_paragraph(f"• {val}", _style("Body", size=9.5, color="#333333", leading=13))
        elif kind == "SKILL":
            skill_style = _style("Skill", size=8.5, color=DARK, leading=11, align=TA_CENTER)
            pill = Table([[_plain_paragraph(val, skill_style)]], colWidths=[col_w - 12])
            pill.setStyle(TableStyle([
                ("BACKGROUND", (0,0), (-1,-1), LIGHT),
                ("TOPPADDING", (0,0), (-1,-1), 4),
                ("BOTTOMPADDING", (0,0), (-1,-1), 4),
                ("LEFTPADDING", (0,0), (-1,-1), 8),
                ("RIGHTPADDING", (0,0), (-1,-1), 8),
            ]))
            return pill
        return Spacer(1, 1)

    left_flows = [to_flowable(k, v, left_w) for k, v in left_items]
    right_flows = [to_flowable(k, v, right_w) for k, v in right_items]

    n = max(len(left_flows), len(right_flows), 1)
    left_flows += [Spacer(1, 1)] * (n - len(left_flows))
    right_flows += [Spacer(1, 1)] * (n - len(right_flows))

    rows = [[l, r] for l, r in zip(left_flows, right_flows)]

    body = Table(rows, colWidths=[left_w, right_w], hAlign="LEFT", splitInRow=1)
    body.setStyle(TableStyle([
        ("VALIGN", (0,0), (-1,-1), "TOP"),
        ("TOPPADDING", (0,0), (-1,-1), 2),
        ("BOTTOMPADDING", (0,0), (-1,-1), 2),
        ("LEFTPADDING", (0,0), (-1,-1), 2),
        ("RIGHTPADDING", (0,0), (-1,-1), 2),
        ("LEFTPADDING", (1,0), (1,-1), 12),
        ("LINEAFTER", (0,0), (0,-1), 0.5, _hex("#e0e0e0")),
    ]))
    story.append(body)

    doc.build(story)
    return buf.getvalue()

# ── CV GENERATOR ──────────────────────────────────────────────────────────
def generate_cv_pdf(data):
    return _profile_pdf(data, publications=data.get("publications", ""))

# ── COVER LETTER GENERATOR ──────────────────────────────────────────────
def generate_cover_letter_pdf(data):
    buf = io.BytesIO()
    theme = THEMES.get(data.get("theme", "Classic Green"), THEMES["Classic Green"])
    PRIMARY = _hex(theme["primary"])
    DARK = _hex(theme["dark"])

    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=LM, rightMargin=RM, topMargin=TM, bottomMargin=BM)
    story = []

    name = data.get("name", "Your Name").strip() or "Your Name"
    email = data.get("email", "").strip()
    phone = data.get("phone", "").strip()
    location = data.get("location", "").strip()

    story.append(_plain_paragraph(name, _style("Name", "Helvetica-Bold", 16, DARK, 20)))
    if email or phone:
        story.append(_plain_paragraph(" | ".join(filter(None, [email, phone])), _style("Contact", size=9, color="#666666", leading=12)))
    if location:
        story.append(_plain_paragraph(location, _style("Contact", size=9, color="#666666", leading=12)))
    story.append(Spacer(1, 8*mm))

    story.append(Paragraph(datetime.now().strftime("%B %d, %Y"), _style("Date", size=9.5, color="#333333", align=TA_RIGHT, sa=6)))
    story.append(Spacer(1, 3*mm))

    company = data.get("cover_company", "Company Name").strip()
    position = data.get("cover_position", "Position").strip()
    recruiter = data.get("cover_recruiter", "").strip()
    if recruiter:
        story.append(_plain_paragraph(recruiter, _style("Recipient", "Helvetica-Bold", 10, "#333333", leading=14)))
    story.append(_plain_paragraph(company, _style("Recipient", "Helvetica-Bold", 10, "#333333", leading=14)))
    if position:
        story.append(_plain_paragraph(f"Re: Application for {position}", _style("Subject", size=10, color="#333333", leading=14, sa=6)))
    story.append(Spacer(1, 3*mm))

    salutation = f"Dear {recruiter if recruiter else 'Hiring Manager'}," if recruiter else "Dear Hiring Manager,"
    story.append(_plain_paragraph(salutation, _style("Body", size=10, color="#333333", leading=16, sa=4)))

    opening = data.get("cover_custom", "").strip()
    if opening:
        story.append(_plain_paragraph(opening, _style("Body", size=10, color="#333333", leading=16, sa=6)))
    else:
        opening_text = f"I am writing to express my strong interest in the {position} position at {company}. " \
                       f"With my experience in {', '.join(data.get('skills') or ['my field'])}, " \
                       f"I am confident I would be a valuable addition to your team."
        story.append(_plain_paragraph(opening_text, _style("Body", size=10, color="#333333", leading=16, sa=6)))

        closing = "I would welcome the opportunity to discuss how my experience can contribute to your success. " \
                  "Thank you for your time and consideration."
        story.append(Paragraph(closing, _style("Body", size=10, color="#333333", leading=16, sa=6)))
    story.append(Spacer(1, 8*mm))
    story.append(Paragraph("Sincerely,", _style("Closing", size=10, color="#333333", leading=16, sa=4)))
    story.append(_plain_paragraph(name, _style("Name", "Helvetica-Bold", 11, DARK, 16)))

    doc.build(story)
    return buf.getvalue()

# ── PROPOSAL GENERATOR ──────────────────────────────────────────────────
def generate_proposal_pdf(data):
    buf = io.BytesIO()
    theme = THEMES.get(data.get("theme", "Classic Green"), THEMES["Classic Green"])
    PRIMARY = _hex(theme["primary"])
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=LM, rightMargin=RM, topMargin=TM, bottomMargin=BM)
    story = []

    title_text = data.get("proposal_title", "Project Proposal")
    story.append(_plain_paragraph(title_text, _style("Title", "Helvetica-Bold", 20, PRIMARY, 28, align=TA_CENTER)))
    story.append(Spacer(1, 3*mm))

    client = data.get("proposal_client", "Client")
    name = data.get("name", "Your Name")
    story.append(Paragraph(f"Prepared for: <b>{escape(client)}</b>", _style("Meta", size=10, color="#333333", leading=16, align=TA_CENTER)))
    story.append(Paragraph(f"Prepared by: <b>{escape(name)}</b>", _style("Meta", size=10, color="#333333", leading=16, align=TA_CENTER)))
    story.append(Paragraph(f"Date: <b>{datetime.now().strftime('%B %d, %Y')}</b>", _style("Meta", size=10, color="#333333", leading=16, align=TA_CENTER)))
    if data.get("proposal_budget"):
        story.append(Paragraph(f"Budget: <b>{escape(data['proposal_budget'])}</b>", _style("Meta", size=10, color="#333333", leading=16, align=TA_CENTER)))
    if data.get("proposal_timeline"):
        story.append(Paragraph(f"Timeline: <b>{escape(data['proposal_timeline'])}</b>", _style("Meta", size=10, color="#333333", leading=16, align=TA_CENTER)))

    story.append(Spacer(1, 8*mm))
    story.append(Paragraph("─" * 50, _style("Separator", size=8, color="#cccccc", leading=10, align=TA_CENTER)))
    story.append(Spacer(1, 6*mm))

    if data.get("proposal_summary"):
        story.append(Paragraph("<b>Executive Summary</b>", _style("Section", "Helvetica-Bold", 12, PRIMARY, 16, sb=6)))
        story.append(_plain_paragraph(data["proposal_summary"], _style("Body", size=10, color="#333333", leading=16, sa=6)))
        story.append(Spacer(1, 3*mm))

    if data.get("proposal_approach"):
        story.append(Paragraph("<b>Approach & Methodology</b>", _style("Section", "Helvetica-Bold", 12, PRIMARY, 16, sb=6)))
        for line in data["proposal_approach"].split('\n'):
            if line.strip():
                story.append(_plain_paragraph(f"• {line.strip()}", _style("Body", size=10, color="#333333", leading=16)))
        story.append(Spacer(1, 3*mm))

    story.append(Paragraph("<b>About Us</b>", _style("Section", "Helvetica-Bold", 12, PRIMARY, 16, sb=6)))
    skills_text = ", ".join(data.get("skills") or ["professional services"])
    about_text = f"{name} brings extensive experience in the field, with expertise in {skills_text}."
    story.append(_plain_paragraph(about_text, _style("Body", size=10, color="#333333", leading=16, sa=6)))

    doc.build(story)
    return buf.getvalue()

# ── EXPERIENCE LETTER GENERATOR ──────────────────────────────────────────
def generate_experience_letter_pdf(data):
    buf = io.BytesIO()
    theme = THEMES.get(data.get("theme", "Classic Green"), THEMES["Classic Green"])
    PRIMARY = _hex(theme["primary"])
    DARK = _hex(theme["dark"])
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=LM, rightMargin=RM, topMargin=TM, bottomMargin=BM)
    story = []

    company = data.get("exp_company", "Company Name")
    story.append(_plain_paragraph(company.upper(), _style("Company", "Helvetica-Bold", 18, PRIMARY, 24, align=TA_CENTER)))
    story.append(Paragraph("─" * 50, _style("Separator", size=10, color="#cccccc", leading=12, align=TA_CENTER)))
    story.append(Spacer(1, 8*mm))

    story.append(Paragraph(f"Date: {datetime.now().strftime('%B %d, %Y')}", _style("Date", size=10, color="#333333", leading=14, align=TA_RIGHT, sa=6)))
    story.append(Spacer(1, 4*mm))

    story.append(Paragraph("<b>TO WHOM IT MAY CONCERN</b>", _style("Subject", "Helvetica-Bold", 11, DARK, 16, align=TA_CENTER, sa=6)))
    story.append(Spacer(1, 6*mm))

    employee = data.get("exp_employee", "Employee Name")
    position = data.get("exp_position", "Position Held")
    period = data.get("exp_period", "Employment Period")
    story.append(Paragraph(f"This is to certify that <b>{escape(employee)}</b> was employed with us as <b>{escape(position)}</b> "
                           f"from <b>{escape(period)}</b>.",
                           _style("Body", size=10.5, color="#333333", leading=18, sa=8)))

    if data.get("exp_remarks"):
        story.append(Paragraph("<b>Performance & Conduct:</b>", _style("Section", "Helvetica-Bold", 10.5, DARK, 16, sb=4)))
        story.append(_plain_paragraph(data["exp_remarks"], _style("Body", size=10, color="#333333", leading=17, sa=8)))

    story.append(_plain_paragraph(f"We wish {employee} all the very best in future endeavors.",
                           _style("Body", size=10, color="#333333", leading=17, sa=8)))
    story.append(Spacer(1, 12*mm))

    issuer = data.get("exp_issuer", "Issuer Name")
    issuer_title = data.get("exp_issuer_title", "Issuer Title")
    story.append(Paragraph(f"<b>{escape(issuer)}</b>", _style("Issuer", "Helvetica-Bold", 11, DARK, 16)))
    story.append(_plain_paragraph(issuer_title, _style("IssuerTitle", size=10, color="#555555", leading=14)))

    doc.build(story)
    return buf.getvalue()
