"""The agent's workflow. One run handles exactly one email, so nothing can carry over."""

from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from .knowledge import KnowledgeBase
from .llm import SupportModel
from .models import Category, IncomingEmail, Mailbox, Review, Status


class TicketState(TypedDict, total=False):
    email: IncomingEmail
    category: Category
    questions: list[str]
    facts: list[str]
    draft: str
    drafts_written: int
    review: Review
    status: Status
    reason: str
    draft_id: str


def build_graph(
    model: SupportModel, knowledge: KnowledgeBase, mailbox: Mailbox, max_drafts: int, search_results: int
):
    def screen(state: TicketState) -> TicketState:
        if state["email"].automated:
            return {"status": Status.SKIPPED, "reason": "Automated message or newsletter"}
        if not state["email"].body:
            return {"status": Status.NEEDS_HUMAN, "reason": "The email has no readable text"}
        return {}

    def classify(state: TicketState) -> TicketState:
        category = model.classify(state["email"])
        if category is Category.UNRELATED:
            return {"category": category, "status": Status.SKIPPED, "reason": "Not a support request"}
        return {"category": category}

    def research(state: TicketState) -> TicketState:
        questions = model.plan_search(state["email"])
        passages = [p for q in questions for p in knowledge.search(q, search_results)]
        return {"questions": questions, "facts": list(dict.fromkeys(p.text for p in passages))}

    def write(state: TicketState) -> TicketState:
        review = state.get("review")
        draft = model.write(
            state["email"],
            state["category"],
            state.get("facts", []),
            previous=state.get("draft", ""),
            feedback=review.feedback if review else "",
        )
        return {"draft": draft, "drafts_written": state.get("drafts_written", 0) + 1}

    def check_draft(state: TicketState) -> TicketState:
        return {"review": model.review(state["email"], state.get("facts", []), state["draft"])}

    def save_draft(state: TicketState) -> TicketState:
        draft_id = mailbox.save_draft(state["email"], state["draft"])
        return {"status": Status.DRAFTED, "draft_id": draft_id}

    def hand_off(state: TicketState) -> TicketState:
        reason = f"No draft passed review after {state['drafts_written']} tries: {state['review'].feedback}"
        return {"status": Status.NEEDS_HUMAN, "reason": reason}

    def after_classify(state: TicketState) -> str:
        if state.get("status"):
            return END
        return "research" if state["category"] is Category.ENQUIRY else "write"

    def after_review(state: TicketState) -> str:
        if state["review"].approved:
            return "save_draft"
        return "write" if state["drafts_written"] < max_drafts else "hand_off"

    graph = StateGraph(TicketState)
    for node in (screen, classify, research, write, check_draft, save_draft, hand_off):
        graph.add_node(node.__name__, node)
    graph.add_edge(START, "screen")
    graph.add_conditional_edges("screen", lambda s: END if s.get("status") else "classify", ["classify", END])
    graph.add_conditional_edges("classify", after_classify, ["research", "write", END])
    graph.add_edge("research", "write")
    graph.add_edge("write", "check_draft")
    graph.add_conditional_edges("check_draft", after_review, ["save_draft", "write", "hand_off"])
    graph.add_edge("save_draft", END)
    graph.add_edge("hand_off", END)
    return graph.compile()
