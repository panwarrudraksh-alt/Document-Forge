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
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Flowable, HRFlowable
)
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT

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

TEMPLATES = ("Classic", "Editorial", "Modern")


class DocumentPDF(SimpleDocTemplate):
    """Page geometry, type and running headers shared by all five generators."""

    def __init__(self, target, data, document_kind):
        template = data.get("template", "Classic")
        self.template = template if template in TEMPLATES else "Classic"
        self.palette = THEMES.get(data.get("theme"), THEMES["Classic Green"])
        self.document_kind = document_kind
        side, top, bottom = {
            "Classic": (LM, TM, BM),
            "Editorial": (24*mm, 26*mm, 22*mm),
            "Modern": (21*mm, 28*mm, 22*mm),
        }[self.template]
        super().__init__(target, pagesize=A4, leftMargin=side, rightMargin=side,
                         topMargin=top, bottomMargin=bottom)

    def beforePage(self):
        if self.template == "Classic":
            return
        c = self.canv
        c.saveState()
        left = self.leftMargin + 6
        right = PAGE_W - self.rightMargin - 6
        accent = _hex(self.palette["dark"])
        c.setFillColor(accent)
        c.setStrokeColor(accent)
        if self.template == "Editorial":
            c.setFont("Times-Italic", 10)
            c.drawCentredString(PAGE_W / 2, PAGE_H - 17*mm, self.document_kind)
            c.setLineWidth(0.55)
            c.line(left, PAGE_H - 20*mm, right, PAGE_H - 20*mm)
            c.line(left, 17*mm, right, 17*mm)
            c.drawCentredString(PAGE_W / 2, 12*mm, str(self.page))
        else:
            c.rect(0, PAGE_H - 3*mm, PAGE_W, 3*mm, stroke=0, fill=1)
            c.rect(left, PAGE_H - 18*mm, 4*mm, 4*mm, stroke=0, fill=1)
            c.setFont("Helvetica-Bold", 9)
            c.drawString(left + 7*mm, PAGE_H - 17.2*mm, self.document_kind.upper())
            c.setFont("Helvetica", 8)
            c.drawRightString(right, 12*mm, f"Page {self.page}")
        c.restoreState()

    def style(self, name, font="Helvetica", size=10, color="#111111", leading=None, align=TA_LEFT, sb=0, sa=0):
        style = _style(name, font, size, color, leading, align, sb, sa)
        if self.template == "Classic":
            return style
        if self.template == "Editorial":
            style.fontName = "Times-Bold" if "Bold" in font else "Times-Roman"
            if name in {"Masthead", "Contact"}:
                style.alignment = TA_CENTER
            if name == "Body":
                style.fontSize = max(11, size)
                style.leading = max(16, style.leading)
        else:
            style.alignment = TA_LEFT
            if name == "Section":
                style.backColor = _hex(self.palette["light"])
                style.borderPadding = 4
                style.spaceBefore = max(8, sb)
                style.spaceAfter = max(7, sa)
        if name == "Masthead":
            style.fontSize, style.leading = 26, 31
            style.textColor = _hex(self.palette["dark"])
        if name in {"Section", "ProfileSection"}:
            style.keepWithNext = True
        return style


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


def _profile_sections(doc, items, summary):
    """Lay out existing profile fields in reading order for both new templates."""
    sections = []
    if summary:
        sections.append(("Profile", [("TEXT", summary)]))
    for kind, text in items:
        if kind == "SEC":
            sections.append((text.title(), []))
        elif kind != "SPACER":
            sections[-1][1].append((kind, text))

    accent = _hex(doc.palette["dark"])
    body_style = doc.style("Body", size=10, leading=15, sa=3)
    styles = {
        "BOLD": doc.style("Role", "Helvetica-Bold", 11, leading=15),
        "MUTED": doc.style("Details", size=9.5, color="#475453", leading=14),
        "TEXT": body_style,
        "BODY": body_style,
    }
    story = []
    for label, entries in sections:
        if label == "Skills":
            entries = [("TEXT", "  ·  ".join(text for _, text in entries))]
        paragraphs = [
            _plain_paragraph(("• " if kind == "BODY" else "") + text, styles[kind])
            for kind, text in entries
        ]
        if doc.template == "Editorial":
            story.append(Paragraph(label, doc.style("ProfileSection", "Times-Bold", 15, accent, 19, sb=9, sa=3)))
            story.extend(paragraphs)
        elif paragraphs:
            label_style = _style("MarginLabel", "Helvetica-Bold", 9, accent, 12)
            rows = [["", paragraph] for paragraph in paragraphs]
            rows[0][0] = Paragraph(label.upper(), label_style)
            label_width = 35*mm
            story.append(Table(rows, colWidths=[label_width, doc.width - 12 - label_width],
                               hAlign="LEFT", splitInRow=1, style=[
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LINEABOVE", (0, 0), (-1, 0), 0.6, _hex(doc.palette["primary"])),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]))
            story.append(Spacer(1, 4*mm))
    return story


def generate_resume_pdf(data):
    return _profile_pdf(data)


def _profile_pdf(data, document_kind="Resume", publications=""):
    buf = io.BytesIO()
    doc = DocumentPDF(buf, data, document_kind)
    PRIMARY = _hex(doc.palette["primary"])
    LIGHT = _hex(doc.palette["light"])
    DARK = _hex(doc.palette["dark"])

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

    if doc.template == "Classic":
        story.append(HeaderBackground(name, title, contact, PRIMARY))
    else:
        story.append(_plain_paragraph(name, doc.style("Masthead", "Helvetica-Bold")))
        if title:
            story.append(_plain_paragraph(title, doc.style("Contact", size=12, leading=17)))
        if contact:
            story.append(_plain_paragraph(contact, doc.style("Contact", size=9, color="#475453", leading=13)))
    story.append(Spacer(1, 6*mm))

    # ── Professional Summary ──
    summary = data.get("summary", "").strip()
    if summary and doc.template == "Classic":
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
            display = {"sql": "SQL", "power bi": "Power BI"}.get(sk.casefold(), sk.title() if sk.islower() else sk)
            left_items.append(("SKILL", display))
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

    if doc.template != "Classic":
        story.extend(_profile_sections(doc, right_items + left_items, summary))
        doc.build(story)
        return buf.getvalue()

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
    return _profile_pdf(data, "Curriculum vitae", publications=data.get("publications", ""))

# ── COVER LETTER GENERATOR ──────────────────────────────────────────────
def generate_cover_letter_pdf(data):
    buf = io.BytesIO()
    doc = DocumentPDF(buf, data, "Cover letter")
    DARK = _hex(doc.palette["dark"])
    story = []

    name = data.get("name", "Your Name").strip() or "Your Name"
    email = data.get("email", "").strip()
    phone = data.get("phone", "").strip()
    location = data.get("location", "").strip()

    story.append(_plain_paragraph(name, doc.style("Masthead", "Helvetica-Bold", 16, DARK, 20)))
    if email or phone:
        story.append(_plain_paragraph(" | ".join(filter(None, [email, phone])), doc.style("Contact", size=9, color="#666666", leading=12)))
    if location:
        story.append(_plain_paragraph(location, doc.style("Contact", size=9, color="#666666", leading=12)))
    story.append(Spacer(1, 8*mm))

    story.append(Paragraph(datetime.now().strftime("%B %d, %Y"), doc.style("Date", size=9.5, color="#333333", align=TA_RIGHT, sa=6)))
    story.append(Spacer(1, 3*mm))

    company = data.get("cover_company", "Company Name").strip()
    position = data.get("cover_position", "Position").strip()
    recruiter = data.get("cover_recruiter", "").strip()
    if recruiter:
        story.append(_plain_paragraph(recruiter, doc.style("Recipient", "Helvetica-Bold", 10, "#333333", leading=14)))
    story.append(_plain_paragraph(company, doc.style("Recipient", "Helvetica-Bold", 10, "#333333", leading=14)))
    if position:
        story.append(_plain_paragraph(f"Re: Application for {position}", doc.style("Subject", size=10, color="#333333", leading=14, sa=6)))
    story.append(Spacer(1, 3*mm))

    salutation = f"Dear {recruiter if recruiter else 'Hiring Manager'}," if recruiter else "Dear Hiring Manager,"
    story.append(_plain_paragraph(salutation, doc.style("Body", size=10, color="#333333", leading=16, sa=4)))

    opening = data.get("cover_custom", "").strip()
    if opening:
        story.append(_plain_paragraph(opening, doc.style("Body", size=10, color="#333333", leading=16, sa=6)))
    else:
        opening_text = f"I am writing to express my strong interest in the {position} position at {company}. " \
                       f"With my experience in {', '.join(data.get('skills') or ['my field'])}, " \
                       f"I am confident I would be a valuable addition to your team."
        story.append(_plain_paragraph(opening_text, doc.style("Body", size=10, color="#333333", leading=16, sa=6)))

        closing = "I would welcome the opportunity to discuss how my experience can contribute to your success. " \
                  "Thank you for your time and consideration."
        story.append(Paragraph(closing, doc.style("Body", size=10, color="#333333", leading=16, sa=6)))
    story.append(Spacer(1, 8*mm))
    story.append(Paragraph("Sincerely,", doc.style("Closing", size=10, color="#333333", leading=16, sa=4)))
    story.append(_plain_paragraph(name, doc.style("Name", "Helvetica-Bold", 11, DARK, 16)))

    doc.build(story)
    return buf.getvalue()

# ── PROPOSAL GENERATOR ──────────────────────────────────────────────────
def generate_proposal_pdf(data):
    buf = io.BytesIO()
    doc = DocumentPDF(buf, data, "Project proposal")
    PRIMARY = _hex(doc.palette["primary"])
    story = []

    title_text = data.get("proposal_title", "Project Proposal")
    story.append(_plain_paragraph(title_text, doc.style("Masthead", "Helvetica-Bold", 20, PRIMARY, 28, align=TA_CENTER)))
    story.append(Spacer(1, 3*mm))

    client = data.get("proposal_client", "Client")
    name = data.get("name", "Your Name")
    story.append(Paragraph(f"Prepared for: <b>{escape(client)}</b>", doc.style("Meta", size=10, color="#333333", leading=16, align=TA_CENTER)))
    story.append(Paragraph(f"Prepared by: <b>{escape(name)}</b>", doc.style("Meta", size=10, color="#333333", leading=16, align=TA_CENTER)))
    story.append(Paragraph(f"Date: <b>{datetime.now().strftime('%B %d, %Y')}</b>", doc.style("Meta", size=10, color="#333333", leading=16, align=TA_CENTER)))
    if data.get("proposal_budget"):
        story.append(Paragraph(f"Budget: <b>{escape(data['proposal_budget'])}</b>", doc.style("Meta", size=10, color="#333333", leading=16, align=TA_CENTER)))
    if data.get("proposal_timeline"):
        story.append(Paragraph(f"Timeline: <b>{escape(data['proposal_timeline'])}</b>", doc.style("Meta", size=10, color="#333333", leading=16, align=TA_CENTER)))

    story.append(Spacer(1, 8*mm))
    if doc.template == "Classic":
        story.append(Paragraph("─" * 50, doc.style("Separator", size=8, color="#cccccc", leading=10, align=TA_CENTER)))
    else:
        story.append(HRFlowable(width="100%", thickness=.6, color=_hex(doc.palette["primary"]), spaceBefore=4))
    story.append(Spacer(1, 6*mm))

    if data.get("proposal_summary"):
        story.append(Paragraph("<b>Executive Summary</b>", doc.style("Section", "Helvetica-Bold", 12, PRIMARY, 16, sb=6)))
        story.append(_plain_paragraph(data["proposal_summary"], doc.style("Body", size=10, color="#333333", leading=16, sa=6)))
        story.append(Spacer(1, 3*mm))

    if data.get("proposal_approach"):
        story.append(Paragraph("<b>Approach & Methodology</b>", doc.style("Section", "Helvetica-Bold", 12, PRIMARY, 16, sb=6)))
        for line in data["proposal_approach"].split('\n'):
            if line.strip():
                story.append(_plain_paragraph(f"• {line.strip()}", doc.style("Body", size=10, color="#333333", leading=16)))
        story.append(Spacer(1, 3*mm))

    story.append(Paragraph("<b>About Us</b>", doc.style("Section", "Helvetica-Bold", 12, PRIMARY, 16, sb=6)))
    skills_text = ", ".join(data.get("skills") or ["professional services"])
    about_text = f"{name} brings extensive experience in the field, with expertise in {skills_text}."
    story.append(_plain_paragraph(about_text, doc.style("Body", size=10, color="#333333", leading=16, sa=6)))

    doc.build(story)
    return buf.getvalue()

# ── EXPERIENCE LETTER GENERATOR ──────────────────────────────────────────
def generate_experience_letter_pdf(data):
    buf = io.BytesIO()
    doc = DocumentPDF(buf, data, "Experience letter")
    PRIMARY = _hex(doc.palette["primary"])
    DARK = _hex(doc.palette["dark"])
    story = []

    company = data.get("exp_company", "Company Name")
    story.append(_plain_paragraph(company.upper(), doc.style("Masthead", "Helvetica-Bold", 18, PRIMARY, 24, align=TA_CENTER)))
    if doc.template == "Classic":
        story.append(Paragraph("─" * 50, doc.style("Separator", size=10, color="#cccccc", leading=12, align=TA_CENTER)))
    else:
        story.append(HRFlowable(width="100%", thickness=.6, color=_hex(doc.palette["primary"]), spaceBefore=4))
    story.append(Spacer(1, 8*mm))

    story.append(Paragraph(f"Date: {datetime.now().strftime('%B %d, %Y')}", doc.style("Date", size=10, color="#333333", leading=14, align=TA_RIGHT, sa=6)))
    story.append(Spacer(1, 4*mm))

    story.append(Paragraph("<b>TO WHOM IT MAY CONCERN</b>", doc.style("Subject", "Helvetica-Bold", 11, DARK, 16, align=TA_CENTER, sa=6)))
    story.append(Spacer(1, 6*mm))

    employee = data.get("exp_employee", "Employee Name")
    position = data.get("exp_position", "Position Held")
    period = data.get("exp_period", "Employment Period")
    story.append(Paragraph(f"This is to certify that <b>{escape(employee)}</b> was employed with us as <b>{escape(position)}</b> "
                           f"from <b>{escape(period)}</b>.",
                           doc.style("Body", size=10.5, color="#333333", leading=18, sa=8)))

    if data.get("exp_remarks"):
        story.append(Paragraph("<b>Performance & Conduct:</b>", doc.style("Section", "Helvetica-Bold", 10.5, DARK, 16, sb=4)))
        story.append(_plain_paragraph(data["exp_remarks"], doc.style("Body", size=10, color="#333333", leading=17, sa=8)))

    story.append(_plain_paragraph(f"We wish {employee} all the very best in future endeavors.",
                           doc.style("Body", size=10, color="#333333", leading=17, sa=8)))
    story.append(Spacer(1, 12*mm))

    issuer = data.get("exp_issuer", "Issuer Name")
    issuer_title = data.get("exp_issuer_title", "Issuer Title")
    story.append(Paragraph(f"<b>{escape(issuer)}</b>", doc.style("Issuer", "Helvetica-Bold", 11, DARK, 16)))
    story.append(_plain_paragraph(issuer_title, doc.style("IssuerTitle", size=10, color="#555555", leading=14)))

    doc.build(story)
    return buf.getvalue()
