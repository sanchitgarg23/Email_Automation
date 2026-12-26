"""The agent's workflow. One run handles exactly one email, so nothing can carry over."""

import re
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from .knowledge import KnowledgeBase
from .llm import SupportModel
from .models import Category, IncomingEmail, Mailbox, Review, Risk, Status


class TicketState(TypedDict, total=False):
    email: IncomingEmail
    category: Category
    risk: Risk
    questions: list[str]
    facts: list[str]
    draft: str
    sources: list[str]
    unanswered: list[str]
    drafts_written: int
    review: Review
    status: Status
    reason: str
    draft_id: str


def fact_title(fact: str) -> str:
    return fact.splitlines()[0].strip("#* ")


# The writer sees numbered facts and sometimes repeats the numbers, which mean nothing to a customer.
FACT_NUMBER = re.compile(r"\bfacts?\s*\[?\d", re.I)
FACT_NOTE = re.compile(r"\s*[(\[](?:see |from |per )?facts?\s*[\d\[][^()\n]{0,30}?[)\]]+|\s*\[\d{1,2}\]", re.I)


def build_graph(
    model: SupportModel, knowledge: KnowledgeBase, mailbox: Mailbox, max_drafts: int, search_results: int
):
    def screen(state: TicketState) -> TicketState:
        if state["email"].automated:
            return {"status": Status.SKIPPED, "reason": "Automated message or newsletter"}
        if not state["email"].body:
            return {"status": Status.NEEDS_HUMAN, "reason": "The email has no readable text"}
        return {}

    def triage(state: TicketState) -> TicketState:
        result = model.triage(state["email"])
        changes: TicketState = {"category": result.category, "risk": result.risk}
        if result.category is Category.UNRELATED:
            changes |= {"status": Status.SKIPPED, "reason": "Not a support request"}
        return changes

    def research(state: TicketState) -> TicketState:
        questions = model.plan_search(state["email"])
        passages = [p for q in questions for p in knowledge.search(q, search_results)]
        return {"questions": questions, "facts": list(dict.fromkeys(p.text for p in passages))}

    def write(state: TicketState) -> TicketState:
        review = state.get("review")
        facts = state.get("facts", [])
        reply = model.write(
            state["email"],
            state["category"],
            facts,
            previous=state.get("draft", ""),
            feedback=review.feedback if review else "",
        )
        # Only facts that were really supplied can be cited.
        cited = [fact_title(facts[n - 1]) for n in reply.sources if 1 <= n <= len(facts)]
        return {
            "draft": FACT_NOTE.sub("", reply.text),
            "sources": list(dict.fromkeys(cited)),
            "unanswered": reply.unanswered,
            "drafts_written": state.get("drafts_written", 0) + 1,
        }

    def check_draft(state: TicketState) -> TicketState:
        if FACT_NUMBER.search(state["draft"]):
            feedback = "Remove every mention of fact numbers. The customer cannot see them."
            return {"review": Review(approved=False, feedback=feedback)}
        return {"review": model.review(state["email"], state.get("facts", []), state["draft"])}

    def save_draft(state: TicketState) -> TicketState:
        draft_id = mailbox.save_draft(state["email"], state["draft"])
        return {"status": Status.DRAFTED, "draft_id": draft_id}

    def hand_off(state: TicketState) -> TicketState:
        """Leave the email for a person. The draft is only a suggestion and never reaches Gmail."""
        if state["risk"] is not Risk.NONE:
            reason = f"Reason: {state['risk'].value}"
        elif has_open_questions(state):
            reason = f"Not covered by company knowledge: {'; '.join(state['unanswered'])}"
        else:
            reason = f"No draft passed review after {state['drafts_written']} tries: {state['review'].feedback}"
        return {"status": Status.NEEDS_HUMAN, "reason": reason}

    def has_open_questions(state: TicketState) -> bool:
        return state["category"] is not Category.FEEDBACK and bool(state["unanswered"])

    def after_triage(state: TicketState) -> str:
        if state.get("status"):
            return END
        return "write" if state["category"] is Category.FEEDBACK else "research"

    def after_write(state: TicketState) -> str:
        return "hand_off" if state["risk"] is not Risk.NONE or has_open_questions(state) else "check_draft"

    def after_review(state: TicketState) -> str:
        if state["review"].approved:
            return "save_draft"
        return "write" if state["drafts_written"] < max_drafts else "hand_off"

    graph = StateGraph(TicketState)
    for node in (screen, triage, research, write, check_draft, save_draft, hand_off):
        graph.add_node(node.__name__, node)
    graph.add_edge(START, "screen")
    graph.add_conditional_edges("screen", lambda s: END if s.get("status") else "triage", ["triage", END])
    graph.add_conditional_edges("triage", after_triage, ["research", "write", END])
    graph.add_edge("research", "write")
    graph.add_conditional_edges("write", after_write, ["check_draft", "hand_off"])
    graph.add_conditional_edges("check_draft", after_review, ["save_draft", "write", "hand_off"])
    graph.add_edge("save_draft", END)
    graph.add_edge("hand_off", END)
    return graph.compile()
