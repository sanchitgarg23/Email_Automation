"""Public demo page. Run it with: streamlit run public_demo/app.py"""

import os
import sys
import tempfile
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:  # Streamlit only adds this file's own folder
    sys.path.insert(0, str(ROOT))

from evals.data import KNOWLEDGE, load_examples, shop_settings  # noqa: E402
from evals.score import load_outcomes  # noqa: E402
from public_demo.limits import MAX_MESSAGE_CHARS, RUNS_PER_VISIT, DailyBudget  # noqa: E402
from support_agent.config import load_settings  # noqa: E402
from support_agent.models import Category, Status  # noqa: E402

REPOSITORY = "https://github.com/sanchitgarg23/Email_Automation"
RESULTS = ROOT / "evals" / "results"
CATEGORY_TEXT = {
    Category.ENQUIRY: "Question",
    Category.COMPLAINT: "Complaint",
    Category.FEEDBACK: "Feedback",
    Category.UNRELATED: "Not support",
}

st.set_page_config(page_title="Support email agent", page_icon="📬")


def show_result(category, status, reason, draft, sources) -> None:
    kind = CATEGORY_TEXT[category] if category else "Unknown"
    if status is Status.DRAFTED:
        st.success(f"**{kind}: reply ready to approve**")
    elif status is Status.NEEDS_HUMAN:
        st.warning(f"**{kind}: handed to a person**")
    elif status is Status.SKIPPED:
        st.info(f"**{kind}: skipped, no reply written**")
    else:
        st.error("The agent could not handle this email.")
        return
    if reason:
        st.text(reason)
    if draft:
        st.markdown("**Suggested reply for that person**" if status is Status.NEEDS_HUMAN else "**Reply**")
        with st.container(border=True):
            st.text(draft)
    if sources:
        st.caption("Based on: " + ", ".join(sources))


@st.cache_data
def saved_runs():
    outcomes = load_outcomes(RESULTS / "dev.json")
    return [(example, outcomes[example.id]) for example in load_examples("dev") if example.id in outcomes]


@st.cache_resource
def daily_budget() -> DailyBudget:
    return DailyBudget()


@st.cache_resource
def shop_knowledge():
    from support_agent.knowledge import KnowledgeBase

    knowledge = KnowledgeBase(Path(tempfile.mkdtemp()) / "knowledge")
    knowledge.sync(KNOWLEDGE)
    return knowledge


def run_live(subject: str, body: str) -> dict:
    """Run the real agent. The email is kept in memory only and is never logged."""
    from support_agent.demo import DemoMailbox
    from support_agent.graph import build_graph
    from support_agent.llm import GroqSupportModel
    from support_agent.models import IncomingEmail

    settings = shop_settings(load_settings())
    email = IncomingEmail(id="live", thread_id="live", sender="Visitor", subject=subject, body=body)
    graph = build_graph(GroqSupportModel(settings), shop_knowledge(), DemoMailbox([]), 2, settings.search_results)
    return graph.invoke({"email": email}, {"recursion_limit": 14})


st.title("Support email agent")
st.write(
    "An AI agent that reads a customer's email, looks up the shop's policies, and writes a reply for staff to "
    "approve. Risky emails go to a person instead. Juniper & Pine is a made-up shop, and no real email is used."
)
st.markdown(f"[See the code on GitHub]({REPOSITORY})")

tab_saved, tab_live, tab_results = st.tabs(["Examples", "Try your own", "How well it works"])

with tab_saved:
    runs = {
        f"{CATEGORY_TEXT[example.category]}: {example.subject}": (example, outcome)
        for example, outcome in sorted(saved_runs(), key=lambda run: list(Category).index(run[0].category))
    }
    example, outcome = runs[st.selectbox("Choose a customer email", list(runs))]
    with st.container(border=True):
        st.text(f"From: {example.sender}\nSubject: {example.subject}\n\n{example.body}")
    show_result(outcome.category, outcome.status, outcome.reason, outcome.draft, outcome.sources)
    st.caption("These are real answers from the agent, saved from its latest evaluation. None were edited.")

with tab_live:
    if os.environ.get("DEMO_LIVE", "").lower() != "true" or not os.environ.get("GROQ_API_KEY"):
        st.info("Live runs are switched off right now. The Examples tab shows real answers from the agent.")
    else:
        st.write("Write to the shop as a customer. You could ask about delivery, returns, mugs or pans.")
        st.caption("Please leave out personal details. Your text is sent to Groq to write the reply. We don't save it.")
        subject = st.text_input("Subject", max_chars=100)
        body = st.text_area("Message", max_chars=MAX_MESSAGE_CHARS, height=150)
        used = st.session_state.setdefault("live_runs", 0)
        if st.button("Run the agent", type="primary", disabled=used >= RUNS_PER_VISIT):
            if not body.strip():
                st.warning("Write a message first.")
            elif not daily_budget().take():
                st.warning("Today's live runs are used up. The Examples tab still works.")
            else:
                st.session_state.live_runs += 1
                try:
                    with st.spinner("Reading, checking the facts and writing..."):
                        state = run_live(subject, body.strip())
                except Exception as error:  # visitors never see internal details
                    print(f"Live demo run failed: {type(error).__name__}", file=sys.stderr)
                    st.error("The agent is not available right now. The Examples tab still works.")
                else:
                    show_result(
                        state.get("category"), state["status"], state.get("reason", ""),
                        state.get("draft", ""), state.get("sources", []),
                    )
        if st.session_state.live_runs >= RUNS_PER_VISIT:
            st.caption(f"You have used your {RUNS_PER_VISIT} live runs for this visit.")

with tab_results:
    st.markdown((RESULTS / "comparison.md").read_text(encoding="utf-8"))
    st.markdown(f"[How this is measured]({REPOSITORY}/blob/main/evals/README.md)")
