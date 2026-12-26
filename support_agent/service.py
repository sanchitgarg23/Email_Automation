"""Runs the agent over a mailbox and records what happened to each email."""

import logging
from collections.abc import Callable

from .config import Settings
from .graph import build_graph
from .knowledge import KnowledgeBase, open_knowledge
from .llm import GroqSupportModel, SupportModel
from .log import EmailLog
from .models import IncomingEmail, Mailbox, ModelError, Result, Status

logger = logging.getLogger(__name__)

# Called as (email, step name, what the step returned).
StepCallback = Callable[[IncomingEmail, str, dict], None]


class SupportService:
    def __init__(
        self, model: SupportModel, knowledge: KnowledgeBase, mailbox: Mailbox, log: EmailLog, settings: Settings
    ):
        self._mailbox = mailbox
        self._log = log
        self._graph = build_graph(model, knowledge, mailbox, settings.max_drafts, settings.search_results)
        # The longest path is screen, triage, research, every write and review, then the ending.
        self._config = {"recursion_limit": 2 * settings.max_drafts + 10}

    def process_inbox(self, on_step: StepCallback | None = None) -> list[Result]:
        """Handle all waiting email. Raises MailboxError or ModelError if a service is unusable."""
        results = []
        for email in self._mailbox.fetch_unanswered():
            if self._log.claim(email):
                results.append(self._process(email, on_step))
        return results

    def _process(self, email: IncomingEmail, on_step: StepCallback | None) -> Result:
        state: dict = {}
        try:
            for update in self._graph.stream({"email": email}, self._config, stream_mode="updates"):
                for step, changes in update.items():
                    state |= changes or {}
                    if on_step:
                        on_step(email, step, changes or {})
        except ModelError:  # every other email would fail too, so stop and leave them for later
            self._log.release(email)
            raise
        except Exception as error:  # one bad email must not stop the rest of the inbox
            logger.exception("Could not process email %s", email.id)
            state |= {"status": Status.FAILED, "reason": f"{type(error).__name__}: {error}"[:500]}
        result = Result(
            email_id=email.id,
            sender=email.sender,
            subject=email.subject,
            status=state["status"],
            category=state.get("category"),
            reason=state.get("reason", ""),
            draft=state.get("draft", ""),
            sources=state.get("sources", []),
            draft_id=state.get("draft_id", ""),
        )
        self._log.finish(result)
        return result


def log_path(settings: Settings, demo: bool):
    return settings.var_dir / ("demo.db" if demo else "emails.db")


def create_service(settings: Settings, mailbox: Mailbox, demo: bool = False) -> SupportService:
    return SupportService(
        GroqSupportModel(settings), open_knowledge(settings), mailbox, EmailLog(log_path(settings, demo)), settings
    )


def open_gmail(settings: Settings) -> Mailbox:
    from .gmail import GmailMailbox  # imported late so the demo does not need Google's libraries

    return GmailMailbox(settings)


def gmail_service(settings: Settings) -> SupportService:
    return create_service(settings, open_gmail(settings))
