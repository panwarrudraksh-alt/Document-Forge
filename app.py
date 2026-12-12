from datetime import date
from pathlib import Path

import streamlit as st
from reportlab.platypus import LayoutError
from streamlit_pdf_viewer import pdf_viewer
from pdf_generator import (
    TEMPLATES, THEMES,
    generate_resume_pdf,
    generate_cv_pdf,
    generate_cover_letter_pdf,
    generate_proposal_pdf,
    generate_experience_letter_pdf
)
from accounts import configuration, connect_account, google_subject, render_account_page
from application_kit import SAMPLE_APPLICATION, build_application_kit
from draft_files import (
    GROUPS, MAX_DRAFT_BYTES, decode_draft, draft_fields, draft_filename, encode_draft, replace_draft,
    review_fields,
)
from job_scraper import get_jobs
from ai_utils import ai_improve_text, ai_autofill_skills, ai_generate_summary, ai_generate_cover_letter
from chat_utils import chat_with_ai

# ---- Page Config ----
st.set_page_config(
    page_title="DocForge – Professional Document Builder",
    page_icon="📄",
    layout="wide",
    initial_sidebar_state="auto"
)

# ---- UI theme (light / dark) ----
if "ui_theme" not in st.session_state:
    st.session_state.ui_theme = "light"

# Load the stylesheet relative to this entry point, including on Streamlit Cloud.
stylesheet = (Path(__file__).parent / "static" / "studio.css").read_text(encoding="utf-8")
st.html(f"<style>{stylesheet}</style>")
if st.session_state.ui_theme == "dark":
    st.html('<span class="studio-dark" hidden></span>')


def page_heading(title, description):
    with st.container(key=f"heading_{st.session_state.page}"):
        st.markdown(
            f'<div class="page-head"><h1>{title}</h1><p>{description}</p>'
            '<div class="header-rule" aria-hidden="true"></div></div>',
            unsafe_allow_html=True,
        )


def pdf_options(prefix, example=None):
    layout = st.radio("Layout template", TEMPLATES, horizontal=True, key=f"{prefix}_template")
    with st.expander("Compare layouts"):
        preview = Path(__file__).parent / "static" / "layouts" / f"{example or prefix}.png"
        st.image(str(preview), caption="Classic, Editorial, and Modern in Classic Green.", width="stretch")
    theme = st.selectbox("PDF theme", list(THEMES), key=f"{prefix}_theme")
    return {"template": layout, "theme": theme}


def render_pdf_output(document, generate, data, owner, missing, controls, preview):
    requested = controls.button(f"Generate {document} PDF", type="primary", width="stretch")
    preview.subheader("Live PDF preview")
    if missing:
        st.session_state.pop("pdf_draft", None)
        if requested:
            preview.error(missing)
        else:
            preview.info(missing)
        return

    # Keep the current file in this session so unrelated reruns preserve the viewer.
    signature = (document, date.today(), data)
    draft = st.session_state.get("pdf_draft")
    if draft is None or draft[0] != signature:
        st.session_state.pop("pdf_draft", None)
        try:
            pdf = generate(data)
        except (LayoutError, ValueError):
            preview.error("This draft could not be laid out. Edit the text or try another layout.")
            return
        if not pdf:
            preview.error("Could not generate this PDF. Edit the draft and try again.")
            return
        draft = (signature, pdf)
        st.session_state.pdf_draft = draft

    pdf = draft[1]
    with preview:
        pdf_viewer(pdf, height=620, zoom_level="auto", render_text=True)
    if requested:
        controls.download_button(
            "Download PDF", data=pdf, mime="application/pdf", on_click="ignore",
            file_name=f"{owner.strip()}_{document}.pdf".replace(" ", "_"), width="stretch",
        )


# ---- Session State ----
if "skills" not in st.session_state:
    st.session_state.skills = []
if "jobs" not in st.session_state:
    st.session_state.jobs = []
# Streamlit removes widget state when its widget is hidden by navigation.
# Keep document drafts available to the other generators for this session.
for key in list(st.session_state):
    if key.startswith(("f_", "cover_", "resume_", "cv_", "prop_", "exp_", "kit_")):
        st.session_state[key] = st.session_state[key]
if "chat_messages" not in st.session_state:
    st.session_state.chat_messages = []
if "page" not in st.session_state:
    st.session_state.page = "Home"
if "pending_improve_exp" not in st.session_state:
    st.session_state.pending_improve_exp = None
if "pending_improve_summary" not in st.session_state:
    st.session_state.pending_improve_summary = None

if st.session_state.pending_improve_exp is not None:
    st.session_state.f_exp_desc = st.session_state.pending_improve_exp
    st.session_state.pending_improve_exp = None
if st.session_state.pending_improve_summary is not None:
    st.session_state.f_summary = st.session_state.pending_improve_summary
    st.session_state.pending_improve_summary = None

# ---- Page navigation helper ----
def go_to_page(page_name):
    st.session_state.page = page_name
    st.rerun()

# ---- Safe AI response helper ----
def safe_ai_response(response):
    if not isinstance(response, str) or not response.strip():
        st.warning("The AI returned an empty response. Please try again.")
        return None
    if response.startswith("⚠"):
        st.warning(response)
        return None
    return response

# Google accounts are optional. Keep guest editing available during setup and outages.
settings = configuration()
subject = google_subject(st.user) if settings else None
owner = settings.get("admin_sub") if settings else None
store = connect_account(settings, subject) if settings else None
account_label = "My account" if subject else "Sign in"

# ---- Sidebar Navigation ----
with st.sidebar:
    st.markdown("""
<div class="brand"><span class="brand-mark" aria-hidden="true"></span><strong>DocForge</strong></div>
""", unsafe_allow_html=True)

    page_choices = ["Home", "Builder", "Draft files", "Application Kit", "Resume", "CV", "Cover Letter", "Proposal", "Experience", "Job Scraper", "AI Assistant"]
    page_map = {
        "Home": "Home",
        "Builder": "Builder",
        "Draft files": "DraftFiles",
        "Application Kit": "ApplicationKit",
        "Resume": "Resume",
        "CV": "CV",
        "Cover Letter": "CoverLetter",
        "Proposal": "Proposal",
        "Experience": "Experience",
        "Job Scraper": "JobScraper",
        "AI Assistant": "AIAssistant"
    }

    if settings:
        page_choices.insert(1, account_label)
        page_map[account_label] = "Account"
        if subject and subject == owner:
            page_choices.append("Site analytics")
            page_map["Site analytics"] = "Analytics"

    def _on_nav_change():
        st.session_state.page = page_map[st.session_state.nav_radio]

    _page_labels = {v: k for k, v in page_map.items()}
    if st.session_state.get("nav_radio") != _page_labels.get(st.session_state.page):
        st.session_state.nav_radio = _page_labels.get(st.session_state.page, "Home")

    selected = st.radio(
        "Navigate",
        page_choices,
        key="nav_radio",
        on_change=_on_nav_change,
        label_visibility="collapsed"
    )
    if selected:
        st.session_state.page = page_map[selected]

    st.markdown("---")
    col1, col2 = st.columns(2)
    col1.metric("Skills", len(st.session_state.skills))
    col2.metric("Jobs", len(st.session_state.jobs))

    st.markdown("---")
    _is_dark = st.session_state.ui_theme == "dark"
    if st.button("Switch to light mode" if _is_dark else "Switch to dark mode", key="ui_theme_toggle", width="stretch"):
        st.session_state.ui_theme = "light" if _is_dark else "dark"
        st.rerun()

# ---- Determine current page ----
page = st.session_state.page

# ---- Helper to get user data ----
def get_user_data():
    return {
        "name": st.session_state.get("f_name", ""),
        "title": st.session_state.get("f_title", ""),
        "email": st.session_state.get("f_email", ""),
        "phone": st.session_state.get("f_phone", ""),
        "location": st.session_state.get("f_loc", ""),
        "linkedin": st.session_state.get("f_linkedin", ""),
        "skills": list(st.session_state.skills),
        "company": st.session_state.get("f_company", ""),
        "role": st.session_state.get("f_exp_role", ""),
        "duration": st.session_state.get("f_duration", ""),
        "exp_desc": st.session_state.get("f_exp_desc", ""),
        "add_exp": st.session_state.get("f_add_exp", ""),
        "degree": st.session_state.get("f_degree", ""),
        "institution": st.session_state.get("f_inst", ""),
        "year": st.session_state.get("f_year", ""),
        "projects": st.session_state.get("f_projects", ""),
        "summary": st.session_state.get("f_summary", ""),
        "languages": st.session_state.get("f_languages", ""),
        "certifications": st.session_state.get("f_certs", ""),
        "theme": "Classic Green",
    }

# ---- Function to render the common info fields (used on each document page) ----
def render_common_info():
    with st.expander("Your Information (edit here)", expanded=False):
        st.markdown("Fill in your details. These will be used for all documents.")
        col1, col2 = st.columns(2)
        with col1:
            st.text_input("Full Name *", key="f_name", placeholder="John Doe")
            st.text_input("Email", key="f_email", placeholder="john@example.com")
            st.text_input("Phone", key="f_phone", placeholder="+1 234 567 890")
        with col2:
            st.text_input("Professional Title", key="f_title", placeholder="Software Engineer")
            st.text_input("Location", key="f_loc", placeholder="San Francisco, CA")
            st.text_input("LinkedIn URL", key="f_linkedin", placeholder="linkedin.com/in/john")

        col1, col2 = st.columns(2)
        with col1:
            st.text_input("Company", key="f_company", placeholder="Tech Corp")
            st.text_input("Role", key="f_exp_role", placeholder="Senior Developer")
            st.text_input("Duration", key="f_duration", placeholder="Jan 2020 – Present")
        with col2:
            st.text_area("Job Description", key="f_exp_desc", placeholder="• Built REST APIs serving 10k users/day\n• Led team of 5 developers", height=120)
            col_ai1, col_ai2 = st.columns([4, 1])
            with col_ai2:
                if st.button("Improve", key="improve_exp_common"):
                    try:
                        improved = ai_improve_text(st.session_state.f_exp_desc, "job description")
                        valid = safe_ai_response(improved)
                        if valid is not None:
                            st.session_state.pending_improve_exp = valid
                            st.rerun()
                    except Exception as e:
                        st.error(f"Error: {str(e)}")

        col1, col2, col3 = st.columns(3)
        with col1:
            st.text_input("Degree", key="f_degree", placeholder="B.Tech Computer Science")
        with col2:
            st.text_input("Institution", key="f_inst", placeholder="Stanford University")
        with col3:
            st.text_input("Year", key="f_year", placeholder="2016 – 2020")

        st.text_area("Professional Summary", key="f_summary", placeholder="Experienced software engineer with 5+ years...", height=100)
        col_ai1, col_ai2 = st.columns([4, 1])
        with col_ai2:
            if st.button("Improve", key="improve_summary_common"):
                try:
                    improved = ai_improve_text(st.session_state.f_summary, "professional summary")
                    valid = safe_ai_response(improved)
                    if valid is not None:
                        st.session_state.pending_improve_summary = valid
                        st.rerun()
                except Exception as e:
                    st.error(f"Error: {str(e)}")

        st.text_area("Projects (one per line)", key="f_projects", placeholder="ResumeForge — AI resume builder\nTaskBot — Slack automation", height=100)

        col1, col2 = st.columns([3, 1])
        with col1:
            new_skill = st.text_input("Add a skill", key="skill_input_common", placeholder="Python, React, SQL...")
        with col2:
            if st.button("Add", width="stretch") and new_skill.strip():
                for entry in new_skill.split(","):
                    skill = entry.strip().lower()
                    if skill and skill not in st.session_state.skills:
                        st.session_state.skills.append(skill)
                st.rerun()

        if st.session_state.skills:
            st.markdown("**Your Skills:**")
            cols = st.columns(6)
            for i, sk in enumerate(st.session_state.skills):
                with cols[i % 6]:
                    if st.button(f"✕ {sk.title()}", key=f"rm_{sk}_common"):
                        st.session_state.skills.remove(sk)
                        st.rerun()
        else:
            st.info("No skills added yet.")

        if st.button("Save Information", type="primary", width="stretch"):
            st.success("Saved for this session. You can download a copy from Draft files.")


def resume_summary_field():
    return st.text_area("Resume summary override (optional)", key="resume_summary", help="Leave blank to use the professional summary from Your Information.", height=100)


def cover_letter_fields():
    col_a, col_b = st.columns(2)
    with col_a:
        cover_company = st.text_input("Company Name *", key="cover_company", placeholder="Google")
        cover_position = st.text_input("Position *", key="cover_position", placeholder="Software Engineer")
    with col_b:
        cover_recruiter = st.text_input("Recruiter Name", key="cover_recruiter", placeholder="Sarah Johnson")
    cover_custom = st.text_area("Letter body (optional)", key="cover_custom", placeholder="Write your letter here, or leave blank to use the template.", height=100)
    return {
        "cover_company": cover_company, "cover_position": cover_position,
        "cover_recruiter": cover_recruiter, "cover_custom": cover_custom,
    }


def render_application_kit():
    page_heading("Application Kit", "Prepare a matching resume and cover letter for one role. Download both PDFs together.")
    sample = st.toggle("Try a sample application", key="kit_sample")
    if not sample:
        render_common_info()

    controls, preview = st.columns(2)
    with controls:
        if sample:
            data = dict(SAMPLE_APPLICATION)
            st.subheader(data["name"])
            st.caption(f"Fictional application for {data['cover_position']} at {data['cover_company']}")
        else:
            data = get_user_data()
            data.update(cover_letter_fields())
            with st.expander("Tailor your resume summary"):
                summary = resume_summary_field()
            data["summary"] = summary.strip() or data["summary"]
        data.update(pdf_options("kit", example="resume"))

    with preview.container(key="kit_folder"):
        st.subheader("Inside your kit")
        required = {
            "name": "Full Name in Your Information",
            "cover_company": "Company Name",
            "cover_position": "Position",
        }
        missing = [label for key, label in required.items() if not data[key].strip()]
        if missing:
            st.session_state.pop("application_kit_draft", None)
            st.info("Fill in these fields to preview and download your kit.")
            st.markdown("\n".join(f"- {label}" for label in missing))
            return

        signature = (date.today(), data)
        draft = st.session_state.get("application_kit_draft")
        if draft is None or draft[0] != signature:
            st.session_state.pop("application_kit_draft", None)
            try:
                kit = build_application_kit(data)
            except (LayoutError, ValueError):
                st.error("Could not lay out this kit. Edit the text or choose another layout.")
                return
            draft = (signature, kit)
            st.session_state.application_kit_draft = draft

        kit = draft[1]
        document = st.radio("Preview document", ["Resume", "Cover letter"], horizontal=True, key="kit_preview")
        pdf_viewer(kit.resume if document == "Resume" else kit.cover_letter, height=620, zoom_level="auto", render_text=True)
    controls.download_button(
        "Download sample kit (ZIP)" if sample else "Download application kit (ZIP)",
        data=kit.archive, file_name=("Sample_" if sample else "") + kit.filename,
        mime="application/zip", on_click="ignore", type="primary", width="stretch",
        icon=":material/download:",
    )


def show_draft_summary(fields):
    if fields.get("f_name"):
        st.text(fields["f_name"])
    sections = [section for section, keys in GROUPS.items() if any(key in fields for key in keys)]
    st.caption("Includes " + ", ".join(sections))
    if fields.get("cover_position") or fields.get("cover_company"):
        st.text(" at ".join(filter(None, [fields.get("cover_position"), fields.get("cover_company")])))
    if fields.get("prop_title"):
        st.text(fields["prop_title"])


def restore_uploaded_draft(fields):
    replace_draft(st.session_state, fields)
    st.session_state.draft_upload_revision = st.session_state.get("draft_upload_revision", 0) + 1
    st.session_state.draft_restored = True


def render_draft_download(fields, empty_hint):
    raw = b""
    if fields:
        try:
            raw = encode_draft(fields)
        except ValueError as error:
            st.error(str(error))
    st.download_button(
        "Download draft", data=raw, file_name=draft_filename(fields), mime="application/json",
        icon=":material/download:", type="primary", on_click="ignore", width="stretch", disabled=not raw,
    )
    if not fields:
        st.caption(empty_hint)


def render_draft_files():
    page_heading("Draft files", "Save your work to your device and pick it up on a later visit.")
    if st.session_state.pop("draft_restored", False):
        st.success("Draft restored. Open Builder or a document to continue editing.")

    if settings:
        if st.button("Manage account drafts" if subject else "Sign in to save drafts across devices"):
            go_to_page("Account")
    current = draft_fields(st.session_state)
    save, restore = st.columns(2)
    with save.container(border=True):
        st.subheader("Save this session")
        render_draft_download(current, "Add a detail in Builder or restore a saved draft to enable the download.")
        if current:
            show_draft_summary(current)
            st.write("The file includes your personal details, document text, and selected layouts and colors.")
        elif st.button("Go to Builder", key="draft_open_builder", icon=":material/edit_document:"):
            go_to_page("Builder")

    with restore.container(border=True):
        st.subheader("Restore from a file")
        revision = st.session_state.get("draft_upload_revision", 0)
        uploaded = st.file_uploader("Choose a DocForge draft (.json)", type=["json"], key=f"draft_upload_{revision}")
        if uploaded is None:
            return
        if uploaded.size > MAX_DRAFT_BYTES:
            st.error("Choose a draft file smaller than 5 MB.")
            return
        try:
            incoming = decode_draft(uploaded.getvalue())
        except ValueError as error:
            st.error(str(error))
            return
        st.markdown("**Ready to restore**")
        show_draft_summary(incoming)
        with st.expander("Review all saved fields"):
            st.dataframe(list(review_fields(incoming)), hide_index=True, width="stretch")
        if current:
            st.warning("Restoring replaces the profile, document text, and design choices in this session. Download your current draft to keep a copy.")
        st.button(
            "Restore this draft", type="primary", width="stretch", on_click=restore_uploaded_draft, args=(incoming,),
        )


# ---- PAGES ----

if page == "Home":
    with st.container(key="studio_hero"):
        intro, preview = st.columns([1.2, 1], vertical_alignment="center")
        with intro:
            st.markdown("""
<div class="studio-intro">
<h1>Document<br><em>studio.</em></h1>
<p>Build a profile once. Turn it into a resume, CV, letter, or proposal whenever you need one.</p>
</div>
""", unsafe_allow_html=True)
            builder_action, draft_action = st.columns(2)
            if builder_action.button("Open builder", key="home_get_started", type="primary", icon=":material/edit_document:"):
                go_to_page("Builder")
            if draft_action.button("Open a draft", key="home_draft", icon=":material/folder_open:"):
                go_to_page("DraftFiles")
            if settings:
                if st.button(account_label, icon=":material/account_circle:", key="home_account"):
                    go_to_page("Account")
                st.caption("We count sessions without logging IP addresses in Document Forge. Saving to an account is optional.")
        with preview:
            st.markdown("""
<div class="paper-scene" role="img" aria-label="Illustrated resume preview">
<div class="paper-stack"><div class="paper-face" aria-hidden="true">
<div class="paper-monogram">AM</div><strong>Alex Morgan</strong><small>Product designer</small>
<div class="paper-rule"></div><b>Experience</b>
<div class="ink-lines"><i></i><i></i><i></i></div>
<b>Education</b><div class="ink-lines"><i></i><i></i></div>
</div></div></div>
""", unsafe_allow_html=True)

    st.header("Create a document")
    documents = [
        ("Resume", "Skills and work history", "Resume", "description"),
        ("CV", "Research and publications", "CV", "school"),
        ("Cover letter", "Introduce yourself to a team", "CoverLetter", "mail"),
        ("Proposal", "Scope, approach, and budget", "Proposal", "assignment"),
        ("Experience letter", "Confirm employment details", "Experience", "work"),
        ("Application kit", "Resume and cover letter in one ZIP", "ApplicationKit", "folder_open"),
    ]
    for offset in range(0, len(documents), 3):
        for column, (title, description, target, icon) in zip(st.columns(3), documents[offset:offset + 3]):
            if column.button(
                f"**{title}**\n\n{description}", key=f"doc_tile_{target}",
                icon=f":material/{icon}:", width="stretch",
            ):
                go_to_page(target)

    st.header("Career tools")
    jobs, assistant = st.columns(2)
    if jobs.button("Find matching jobs", key="home_jobs", icon=":material/search:", width="stretch"):
        go_to_page("JobScraper")
    if assistant.button("Open AI assistant", key="home_assistant", icon=":material/auto_awesome:", width="stretch"):
        go_to_page("AIAssistant")

    with st.expander("About DocForge"):
        st.markdown("Built by **Rudraksh Panwar**, a B.Sc Computer Science student at IIMT College of Science and Technology.")
        st.write("I built DocForge to help students and professionals create polished documents. My skills include MySQL and Python, and I am learning GUI development and operating systems.")
    with st.expander("Support the developer"):
        st.write("If DocForge helped you, you can support its development by scanning the code with your UPI app.")
        st.image(str(Path(__file__).with_name("api_qr.jpeg")), width=200)

# ---- BUILDER ----
elif page in ("Account", "Analytics") and settings:
    render_account_page(page, store, subject, owner, render_draft_download)

elif page == "Builder":
    page_heading("Document Builder", "Fill your information once. All documents will use this data.")

    draft_download = st.container()
    tabs = st.tabs(["Personal", "Experience", "Education", "Skills", "Extra"])

    with tabs[0]:
        col1, col2 = st.columns(2)
        with col1:
            st.text_input("Full Name *", key="f_name", placeholder="John Doe")
            st.text_input("Email", key="f_email", placeholder="john@example.com")
            st.text_input("Phone", key="f_phone", placeholder="+1 234 567 890")
        with col2:
            st.text_input("Professional Title", key="f_title", placeholder="Software Engineer")
            st.text_input("Location", key="f_loc", placeholder="San Francisco, CA")
            st.text_input("LinkedIn URL", key="f_linkedin", placeholder="linkedin.com/in/john")

    with tabs[1]:
        col1, col2 = st.columns(2)
        with col1:
            st.text_input("Company", key="f_company", placeholder="Tech Corp")
            st.text_input("Role", key="f_exp_role", placeholder="Senior Developer")
        with col2:
            st.text_input("Duration", key="f_duration", placeholder="Jan 2020 – Present")
        st.text_area("Job Description", key="f_exp_desc", placeholder="• Built REST APIs serving 10k users/day\n• Led team of 5 developers", height=120)
        col_ai1, col_ai2 = st.columns([4, 1])
        with col_ai2:
            if st.button("Improve", key="improve_exp"):
                try:
                    improved = ai_improve_text(st.session_state.f_exp_desc, "job description")
                    valid = safe_ai_response(improved)
                    if valid is not None:
                        st.session_state.pending_improve_exp = valid
                        st.rerun()
                except Exception as e:
                    st.error(f"Error: {str(e)}")

    with tabs[2]:
        col1, col2, col3 = st.columns(3)
        with col1:
            st.text_input("Degree", key="f_degree", placeholder="B.Tech Computer Science")
        with col2:
            st.text_input("Institution", key="f_inst", placeholder="Stanford University")
        with col3:
            st.text_input("Year", key="f_year", placeholder="2016 – 2020")

    with tabs[3]:
        col1, col2 = st.columns([3, 1])
        with col1:
            new_skill = st.text_input("Add a skill", key="skill_input", placeholder="Python, React, SQL...")
        with col2:
            if st.button("Add", width="stretch") and new_skill.strip():
                for entry in new_skill.split(","):
                    skill = entry.strip().lower()
                    if skill and skill not in st.session_state.skills:
                        st.session_state.skills.append(skill)
                st.rerun()

        job_title_for_skills = st.text_input("Job Title for Skill Suggestions", placeholder="e.g., Data Scientist")
        if st.button("Suggest Skills") and job_title_for_skills:
            try:
                suggested = ai_autofill_skills(job_title_for_skills)
                valid = safe_ai_response(suggested)
                if valid is not None:
                    skills_list = [s.strip().lower() for s in valid.split(',') if s.strip()]
                    for sk in skills_list:
                        if sk not in st.session_state.skills:
                            st.session_state.skills.append(sk)
                    st.rerun()
            except Exception as e:
                st.error(f"Error: {str(e)}")

        if st.session_state.skills:
            st.markdown("**Your Skills:**")
            cols = st.columns(6)
            for i, sk in enumerate(st.session_state.skills):
                with cols[i % 6]:
                    if st.button(f"✕ {sk.title()}", key=f"rm_{sk}"):
                        st.session_state.skills.remove(sk)
                        st.rerun()
        else:
            st.info("No skills added yet.")

        st.text_area("Projects (one per line)", key="f_projects", placeholder="ResumeForge — AI resume builder\nTaskBot — Slack automation", height=100)

    with tabs[4]:
        st.text_area("Professional Summary", key="f_summary", placeholder="Experienced software engineer with 5+ years...", height=100)
        col_ai1, col_ai2 = st.columns([4, 1])
        with col_ai2:
            if st.button("Improve", key="improve_summary"):
                try:
                    improved = ai_improve_text(st.session_state.f_summary, "professional summary")
                    valid = safe_ai_response(improved)
                    if valid is not None:
                        st.session_state.pending_improve_summary = valid
                        st.rerun()
                except Exception as e:
                    st.error(f"Error: {str(e)}")

    with draft_download:
        render_draft_download(
            draft_fields(st.session_state),
            "Enter a detail below, then press Tab or tap outside the field to enable the download.",
        )

    save, files = st.columns(2)
    if save.button("Save Information", type="primary", width="stretch"):
        st.success("Saved for this session. Download a draft to keep it for later.")
    if files.button("Open draft files", width="stretch", icon=":material/folder_open:"):
        go_to_page("DraftFiles")

elif page == "DraftFiles":
    render_draft_files()

elif page == "ApplicationKit":
    render_application_kit()

# ---- RESUME ----
elif page == "Resume":
    page_heading("Resume Generator", "Create an ATS-optimized professional resume.")

    render_common_info()

    controls, preview = st.columns(2)
    with controls:
        appearance = pdf_options("resume")
        summary = resume_summary_field()

    data = get_user_data()
    data.update(appearance)
    data["summary"] = summary.strip() or data["summary"]
    missing = "" if data["name"].strip() else "Enter your full name in Your Information to preview your resume."
    render_pdf_output("Resume", generate_resume_pdf, data, data["name"], missing, controls, preview)

# ---- CV ----
elif page == "CV":
    page_heading("CV Generator", "Create a comprehensive curriculum vitae.")

    render_common_info()

    controls, preview = st.columns(2)
    with controls:
        appearance = pdf_options("cv")
        publications = st.text_area("Publications (one per line)", key="cv_publications", placeholder="• Smith, J. (2023). 'AI in Healthcare.' Journal of AI, 12(3), 45-67.", height=80)

    data = get_user_data()
    data.update(appearance, publications=publications)
    missing = "" if data["name"].strip() else "Enter your full name in Your Information to preview your CV."
    render_pdf_output("CV", generate_cv_pdf, data, data["name"], missing, controls, preview)

# ---- COVER LETTER ----
elif page == "CoverLetter":
    page_heading("Cover Letter Generator", "Personalized cover letters for job applications.")

    render_common_info()

    controls, preview = st.columns(2)
    with controls:
        letter = cover_letter_fields()
        appearance = pdf_options("cover")

    data = get_user_data()
    data.update(letter, **appearance)
    missing = ""
    if not data["name"].strip():
        missing = "Enter your full name in Your Information to preview your cover letter."
    elif not (letter["cover_company"].strip() and letter["cover_position"].strip()):
        missing = "Enter the company name and position to preview your cover letter."
    render_pdf_output("Cover Letter", generate_cover_letter_pdf, data, data["name"], missing, controls, preview)

# ---- PROPOSAL ----
elif page == "Proposal":
    page_heading("Proposal Generator", "Professional project proposals for clients.")

    render_common_info()

    controls, preview = st.columns(2)
    with controls:
        col_a, col_b = st.columns(2)
        with col_a:
            proposal_title = st.text_input("Proposal Title *", key="prop_title", placeholder="AI-Powered Customer Support")
            proposal_client = st.text_input("Client/Organization *", key="prop_client", placeholder="ABC Corp")
        with col_b:
            proposal_budget = st.text_input("Budget", key="prop_budget", placeholder="$50,000 – $75,000")
            proposal_timeline = st.text_input("Timeline", key="prop_timeline", placeholder="3 months")
        proposal_summary = st.text_area("Executive Summary *", key="prop_summary", placeholder="This proposal outlines...", height=100)
        proposal_approach = st.text_area("Approach/Methodology *", key="prop_approach", placeholder="1. Requirement Analysis\n2. Design\n3. Development\n4. Testing", height=80)
        appearance = pdf_options("prop")

    data = get_user_data()
    data.update(
        appearance, proposal_title=proposal_title, proposal_client=proposal_client,
        proposal_budget=proposal_budget, proposal_timeline=proposal_timeline,
        proposal_summary=proposal_summary, proposal_approach=proposal_approach,
    )
    missing = ""
    if not data["name"].strip():
        missing = "Enter your full name in Your Information to preview your proposal."
    elif not all(value.strip() for value in (proposal_title, proposal_client, proposal_summary, proposal_approach)):
        missing = "Enter the title, client, executive summary, and approach to preview your proposal."
    render_pdf_output("Proposal", generate_proposal_pdf, data, data["name"], missing, controls, preview)

# ---- EXPERIENCE LETTER ----
elif page == "Experience":
    page_heading("Experience Letter Generator", "Employment verification letters.")

    render_common_info()

    controls, preview = st.columns(2)
    with controls:
        col_a, col_b = st.columns(2)
        with col_a:
            exp_company = st.text_input("Company Name *", key="exp_company", placeholder="TechCorp Inc.")
            exp_employee = st.text_input("Employee Name *", key="exp_employee", placeholder="John Doe")
            exp_position = st.text_input("Position Held *", key="exp_position", placeholder="Senior Developer")
        with col_b:
            exp_period = st.text_input("Employment Period *", key="exp_period", placeholder="Jan 2020 – Dec 2023")
            exp_issuer = st.text_input("Issuer Name *", key="exp_issuer", placeholder="Jane Smith")
            exp_issuer_title = st.text_input("Issuer Title *", key="exp_issuer_title", placeholder="HR Manager")
        exp_remarks = st.text_area("Performance Remarks *", key="exp_remarks", placeholder="John was an exceptional employee...", height=80)
        appearance = pdf_options("exp")

    data = {
        "exp_company": exp_company, "exp_employee": exp_employee,
        "exp_position": exp_position, "exp_period": exp_period, "exp_remarks": exp_remarks,
        "exp_issuer": exp_issuer, "exp_issuer_title": exp_issuer_title,
    }
    missing = "" if all(value.strip() for value in data.values()) else "Complete the starred fields to preview your experience letter."
    data.update(appearance)
    render_pdf_output("Experience Letter", generate_experience_letter_pdf, data, exp_employee, missing, controls, preview)

# ---- JOB SCRAPER ----
elif page == "JobScraper":
    page_heading("Job Scraper", "Find jobs and match your skills.")

    col1, col2 = st.columns([2, 1])
    with col1:
        role = st.text_input("Job Role", value="Python Developer")
        source = st.selectbox("Source", ["RemoteOK (live)", "Simulated"])
        if st.button("Scrape Jobs", type="primary", width="stretch"):
            with st.spinner("Fetching jobs..."):
                jobs = get_jobs(role, source, st.session_state.skills)
                st.session_state.jobs = jobs
            if jobs:
                st.success(f"Found {len(jobs)} jobs!")
    with col2:
        st.metric("Total Jobs", len(st.session_state.jobs))
        if st.session_state.jobs:
            avg = sum(j["match"] for j in st.session_state.jobs) / len(st.session_state.jobs)
            st.metric("Avg Match", f"{avg:.1f}%")

    st.markdown("---")
    if st.session_state.jobs:
        st.subheader("Job Listings")
        if st.session_state.jobs[0].get("source") == "Simulated":
            st.caption("Showing sample jobs from the simulated dataset.")
        for job in st.session_state.jobs[:10]:
            with st.container():
                col_a, col_b = st.columns([3, 1])
                with col_a:
                    st.markdown(f"**{job['title']}**")
                    st.markdown(f"{job['company']} · {job['loc']} · {job['type']}")
                with col_b:
                    tone = "ok" if job["match"] >= 70 else "warn" if job["match"] >= 40 else "bad"
                    st.markdown(f"<div class='match {tone}'>{job['match']}%<span>match</span></div>", unsafe_allow_html=True)
                st.markdown("---")
    else:
        st.info("No jobs found. Click 'Scrape Jobs' to search.")

# ---- AI ASSISTANT ----
elif page == "AIAssistant":
    page_heading("AI Document Assistant", "Get AI‑powered suggestions to improve your documents and career content.")

    tab_ai = st.tabs(["Improve Text", "Generate Summary", "Suggest Skills", "Cover Letter"])

    with tab_ai[0]:
        text_to_improve = st.text_area("Paste text to improve", height=150)
        if st.button("Improve Text"):
            if text_to_improve:
                improved = ai_improve_text(text_to_improve)
                valid = safe_ai_response(improved)
                if valid is not None:
                    st.markdown("### Improved Version")
                    st.write(valid)
            else:
                st.warning("Please enter some text.")

    with tab_ai[1]:
        if st.button("Generate Professional Summary"):
            skills = ", ".join(st.session_state.skills)
            experience = st.session_state.get("f_exp_desc", "")
            name = st.session_state.get("f_name", "Candidate")
            title = st.session_state.get("f_title", "Professional")
            summary = ai_generate_summary(name, title, skills, experience)
            valid = safe_ai_response(summary)
            if valid is not None:
                st.session_state.ai_summary = valid
        if st.session_state.get("ai_summary"):
            st.markdown("### Generated Summary")
            st.write(st.session_state.ai_summary)
            if st.button("Use This Summary"):
                st.session_state.f_summary = st.session_state.ai_summary
                st.success("Professional summary saved to your profile.")

    with tab_ai[2]:
        job_title = st.text_input("Job Title", placeholder="e.g., Data Scientist")
        if st.button("Suggest Skills"):
            if job_title:
                skills = ai_autofill_skills(job_title)
                valid = safe_ai_response(skills)
                if valid is not None:
                    st.session_state.ai_skills = [s.strip() for s in valid.split(",") if s.strip()]
            else:
                st.warning("Enter a job title.")
        if st.session_state.get("ai_skills"):
            st.markdown("### Suggested Skills")
            for skill in st.session_state.ai_skills:
                st.write(f"• {skill}")
            if st.button("Add All to My Skills"):
                for skill in st.session_state.ai_skills:
                    if skill.lower() not in st.session_state.skills:
                        st.session_state.skills.append(skill.lower())
                st.success("Suggestions added to your skills.")

    with tab_ai[3]:
        col1, col2 = st.columns(2)
        with col1:
            company = st.text_input("Company Name", placeholder="Google")
            position = st.text_input("Position", placeholder="Software Engineer")
        with col2:
            recruiter = st.text_input("Recruiter Name (optional)", placeholder="Sarah Johnson")
        if st.button("Generate Cover Letter"):
            if company and position:
                skills = ", ".join(st.session_state.skills)
                experience = st.session_state.get("f_exp_desc", "")
                name = st.session_state.get("f_name", "Candidate")
                letter = ai_generate_cover_letter(name, position, company, skills, experience)
                valid = safe_ai_response(letter)
                if valid is not None:
                    st.session_state.ai_letter = {
                        "cover_company": company,
                        "cover_position": position,
                        "cover_recruiter": recruiter,
                        "cover_custom": valid,
                    }
            else:
                st.warning("Please fill in company and position.")
        if st.session_state.get("ai_letter"):
            st.markdown("### Generated Cover Letter")
            st.write(st.session_state.ai_letter["cover_custom"])
            if st.button("Use This Cover Letter"):
                st.session_state.update(st.session_state.ai_letter)
                go_to_page("CoverLetter")

# ---- Career chat ----
with st.expander("Chat with the DocForge assistant"):
    for msg in st.session_state.chat_messages:
        with st.chat_message(msg["role"]):
            st.write(msg["content"])

    prompt = st.chat_input("Ask about resumes, careers, or documents...", key="chat_input")
    if prompt:
        response = chat_with_ai(prompt, st.session_state.chat_messages)
        st.session_state.chat_messages.extend([
            {"role": "user", "content": prompt},
            {"role": "assistant", "content": response},
        ])
        st.rerun()

st.markdown('<footer class="studio-footer">DocForge · Built by Rudraksh Panwar</footer>', unsafe_allow_html=True)
