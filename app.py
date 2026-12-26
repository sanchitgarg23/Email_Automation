"""Streamlit dashboard: streamlit run app.py"""

from html import escape

import streamlit as st

from support_agent.config import ROOT, load_settings
from support_agent.demo import SAMPLES, DemoMailbox
from support_agent.log import EmailLog
from support_agent.models import IncomingEmail, MailboxError, ModelError, Status
from support_agent.service import create_service, log_path, open_gmail

st.set_page_config(page_title="SG AI Email Automation", page_icon="📬", layout="wide")
settings = load_settings()

# Styling
st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');
    
    html, body, [class*="css"] {
        font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif;
    }

    /* Main Container Padding */
    .block-container {
        padding-top: 2rem;
        padding-bottom: 3rem;
        max-width: 1400px;
    }

    /* Hero Header Card */
    .hero-card {
        background: linear-gradient(135deg, rgba(30, 41, 59, 0.7) 0%, rgba(15, 23, 42, 0.9) 100%);
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 16px;
        padding: 24px 28px;
        margin-bottom: 24px;
        box-shadow: 0 10px 30px -10px rgba(0, 0, 0, 0.5);
    }

    .hero-title {
        font-size: 1.85rem;
        font-weight: 800;
        background: linear-gradient(135deg, #ffffff 0%, #94a3b8 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        margin: 0;
        padding: 0;
    }

    .hero-subtitle {
        color: #94a3b8;
        font-size: 0.95rem;
        margin-top: 6px;
        margin-bottom: 14px;
    }

    /* Badges */
    .badge-pill {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        padding: 4px 12px;
        border-radius: 9999px;
        font-size: 0.78rem;
        font-weight: 600;
        border: 1px solid rgba(255, 255, 255, 0.08);
        background: rgba(255, 255, 255, 0.04);
        color: #e2e8f0;
        margin-right: 8px;
    }

    .badge-dot {
        width: 8px;
        height: 8px;
        border-radius: 50%;
        background-color: #10b981;
        box-shadow: 0 0 8px #10b981;
    }

    /* Metric Tiles */
    .metric-box {
        background: rgba(17, 24, 39, 0.6);
        border: 1px solid rgba(255, 255, 255, 0.07);
        border-radius: 12px;
        padding: 18px 20px;
        transition: transform 0.2s ease, border-color 0.2s ease;
    }
    .metric-box:hover {
        transform: translateY(-2px);
        border-color: rgba(99, 102, 241, 0.4);
    }
    .metric-label {
        font-size: 0.8rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        color: #94a3b8;
    }
    .metric-value {
        font-size: 1.75rem;
        font-weight: 800;
        color: #f8fafc;
        margin-top: 4px;
    }

    /* Pipeline Visualizer */
    .pipeline-container {
        display: flex;
        align-items: center;
        justify-content: space-between;
        background: rgba(15, 23, 42, 0.6);
        border: 1px solid rgba(255, 255, 255, 0.06);
        border-radius: 14px;
        padding: 16px 20px;
        margin-bottom: 24px;
        overflow-x: auto;
    }
    .pipeline-step {
        display: flex;
        flex-direction: column;
        align-items: center;
        text-align: center;
        min-width: 110px;
    }
    .step-icon {
        width: 38px;
        height: 38px;
        border-radius: 10px;
        display: flex;
        align-items: center;
        justify-content: center;
        background: rgba(99, 102, 241, 0.12);
        border: 1px solid rgba(99, 102, 241, 0.3);
        color: #818cf8;
        font-weight: 700;
        font-size: 0.95rem;
        margin-bottom: 6px;
    }
    .step-name {
        font-size: 0.76rem;
        font-weight: 600;
        color: #cbd5e1;
    }
    .step-arrow {
        color: #475569;
        font-size: 1.1rem;
        margin: 0 4px;
    }

    /* Email Card */
    .draft-card {
        background: rgba(17, 24, 39, 0.7);
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 14px;
        padding: 22px;
        margin-bottom: 18px;
        transition: border-color 0.2s ease;
    }
    .draft-card:hover {
        border-color: rgba(99, 102, 241, 0.4);
    }
    .draft-header {
        display: flex;
        justify-content: space-between;
        align-items: flex-start;
        margin-bottom: 14px;
        border-bottom: 1px solid rgba(255, 255, 255, 0.06);
        padding-bottom: 12px;
    }
    .sender-avatar {
        width: 40px;
        height: 40px;
        border-radius: 10px;
        background: linear-gradient(135deg, #6366f1 0%, #4338ca 100%);
        color: white;
        display: flex;
        align-items: center;
        justify-content: center;
        font-weight: 700;
        font-size: 1.1rem;
    }
    .cat-enquiry {
        background: rgba(59, 130, 246, 0.15);
        color: #60a5fa;
        border: 1px solid rgba(59, 130, 246, 0.3);
        padding: 4px 10px;
        border-radius: 20px;
        font-size: 0.75rem;
        font-weight: 600;
    }
    .cat-complaint {
        background: rgba(245, 158, 11, 0.15);
        color: #fbbf24;
        border: 1px solid rgba(245, 158, 11, 0.3);
        padding: 4px 10px;
        border-radius: 20px;
        font-size: 0.75rem;
        font-weight: 600;
    }
    .cat-feedback {
        background: rgba(16, 185, 129, 0.15);
        color: #34d399;
        border: 1px solid rgba(16, 185, 129, 0.3);
        padding: 4px 10px;
        border-radius: 20px;
        font-size: 0.75rem;
        font-weight: 600;
    }
</style>
""", unsafe_allow_html=True)

STEP_TEXT = {
    "screen": "Checked the message",
    "triage": "Classified",
    "research": "Searched company knowledge",
    "write": "Wrote a draft",
    "check_draft": "Reviewed the draft",
    "save_draft": "Saved the draft",
    "hand_off": "Handed off to a person",
}
STATUS_TEXT = {
    Status.DRAFTED: ("Draft ready", "cat-feedback"),
    Status.NEEDS_HUMAN: ("Needs a person", "cat-complaint"),
    Status.FAILED: ("Failed", "cat-complaint"),
    Status.SKIPPED: ("Skipped", "cat-enquiry"),
    Status.PROCESSING: ("In progress", "cat-enquiry"),
}


def describe(step: str, changes: dict) -> str:
    text = STEP_TEXT[step]
    if "category" in changes:
        text += f": {changes['category'].value}"
    if "questions" in changes:
        text += f": {len(changes['facts'])} passages found"
    if "review" in changes:
        text += ": approved" if changes["review"].approved else ": changes needed"
    return text


def run_agent(make_mailbox, demo: bool) -> None:
    problem = ""
    with st.status("Working...", expanded=True) as box:
        try:
            service = create_service(settings, make_mailbox(), demo=demo)
            results = service.process_inbox(
                lambda email, step, changes: box.text(f"{email.sender}: {describe(step, changes)}")
            )
        except (MailboxError, ModelError, ValueError) as error:
            problem = str(error)
            box.update(label="Could not run", state="error", expanded=False)
        else:
            failed = sum(result.status is Status.FAILED for result in results)
            label = f"Handled {len(results)} email(s)" if results else "No new email to handle"
            box.update(
                label=f"{label}, {failed} failed" if failed else label,
                state="error" if failed else "complete",
                expanded=False,
            )
    if problem:  # outside the box, which hides its contents when it closes
        st.error(problem)


def show_log(demo: bool) -> None:
    log = EmailLog(log_path(settings, demo))
    counts = log.counts()
    shown = [
        ("Drafts ready", counts["drafted"], "#34d399"),
        ("Need a person", counts["needs_human"], "#fbbf24"),
        ("Skipped", counts["skipped"], "#94a3b8"),
        ("Failed", counts["failed"], "#f87171"),
    ]
    for column, (label, value, colour) in zip(st.columns(4), shown, strict=True):
        column.markdown(
            f'<div class="metric-box"><div class="metric-label">{label}</div>'
            f'<div class="metric-value" style="color:{colour}">{value}</div></div>',
            unsafe_allow_html=True,
        )
    st.write("")

    results = log.recent()
    if not results:
        st.info("Nothing here yet.")
    for result in results:
        label, css_class = STATUS_TEXT[result.status]
        category = result.category.value.replace("_", " ") if result.category else "not classified"
        # Sender and subject come from strangers, so they are escaped before going into HTML.
        st.markdown(
            f'''<div class="draft-card"><div class="draft-header">
            <div><div style="font-weight:700">{escape(result.subject or "(no subject)")}</div>
            <div style="color:#94a3b8;font-size:0.85rem">{escape(result.sender)} · {category}</div></div>
            <span class="{css_class}">{label}</span></div></div>''',
            unsafe_allow_html=True,
        )
        if result.reason:
            st.text(result.reason)
        if result.draft:
            suggestion = result.status is not Status.DRAFTED
            with st.expander("View suggested reply (not saved to Gmail)" if suggestion else "View draft"):
                if result.sources:
                    st.caption("Based on: " + ", ".join(result.sources))
                st.text_area("Draft", result.draft, height=260, key=f"draft-{result.email_id}", disabled=True)


with st.sidebar:
    st.markdown("### Setup")
    st.markdown(f"**Gmail:** {settings.my_email or 'not set'}")
    st.markdown(f"**Model:** {settings.groq_model}")
    st.markdown("**Mode:** drafts only, never sends")
    if not settings.groq_api_key:
        st.warning("Add GROQ_API_KEY to your .env file to run the agent.")

st.markdown(
    """<div class="hero-card"><h1 class="hero-title">SG AI Email Automation</h1>
    <p class="hero-subtitle">Reads support email, looks up the facts, and drafts replies for you to approve.</p>
    </div>""",
    unsafe_allow_html=True,
)

tab_inbox, tab_demo, tab_knowledge = st.tabs(["Inbox", "Try it", "Knowledge"])

with tab_inbox:
    if st.button("Check Gmail now", type="primary"):
        run_agent(lambda: open_gmail(settings), demo=False)
    show_log(demo=False)

with tab_demo:
    st.caption("Uses a pretend mailbox. Nothing reaches Gmail.")
    name = st.selectbox("Start from", [*SAMPLES, "Blank"])
    sample = SAMPLES.get(name) or IncomingEmail(id="blank", thread_id="blank", sender="customer@example.com")
    sender = st.text_input("From", sample.sender, key=f"from-{name}")
    subject = st.text_input("Subject", sample.subject, key=f"subject-{name}")
    body = st.text_area("Message", sample.body, height=170, key=f"body-{name}")
    left, right = st.columns(2)
    if left.button("Run this email", type="primary", width="stretch"):
        email = sample.model_copy(update={"sender": sender, "subject": subject, "body": body.strip()})
        run_agent(lambda: DemoMailbox([email]), demo=True)
    if right.button("Run all three samples", width="stretch"):
        run_agent(DemoMailbox, demo=True)
    show_log(demo=True)

with tab_knowledge:
    st.caption(f"Searches the files in {settings.knowledge_dir.relative_to(ROOT)}/ by meaning.")
    question = st.text_input("Question", "What does the Pro plan cost?")
    if st.button("Search"):
        from support_agent.knowledge import open_knowledge

        for passage in open_knowledge(settings).search(question, settings.search_results):
            with st.expander(f"{passage.source} · cosine distance {passage.distance:.2f}", expanded=True):
                st.markdown(passage.text)
