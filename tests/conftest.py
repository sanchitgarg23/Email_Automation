"""Fakes for everything outside the project: the model, embeddings and mailbox."""

import pytest

from support_agent.config import Settings
from support_agent.knowledge import KnowledgeBase
from support_agent.log import EmailLog
from support_agent.models import Category, IncomingEmail, MailboxError, Reply, Review, Risk, Triage
from support_agent.service import SupportService


def make_email(number=1, **changes) -> IncomingEmail:
    fields = {
        "id": f"id-{number}", "thread_id": f"thread-{number}", "sender": f"customer{number}@example.com",
        "subject": f"Subject {number}", "body": f"Body {number}", "message_id": f"<{number}@example.com>",
    }
    return IncomingEmail(**fields | changes)


def fake_embed(texts):
    """Letter counts: crude, repeatable, and needs no model download."""
    return [[float(text.lower().count(letter)) + 0.01 for letter in "abcdefghijklmnopqrstuvwxyz"] for text in texts]


class FakeModel:
    """Approves everything by default. Records each call to write()."""

    def __init__(self, category=Category.ENQUIRY, reviews=None, crash_on=(), risk=Risk.NONE, unanswered=()):
        self.category, self.reviews, self.crash_on = category, reviews or {}, crash_on
        self.risk, self.unanswered = risk, list(unanswered)
        self.writes = []

    def triage(self, email):
        if email.id in self.crash_on:
            raise RuntimeError("model unavailable")
        category = self.category[email.id] if isinstance(self.category, dict) else self.category
        return Triage(category=category, risk=self.risk)

    def plan_search(self, email):
        return ["What does it cost?"]

    def write(self, email, category, facts, previous, feedback):
        self.writes.append({"id": email.id, "facts": facts, "previous": previous, "feedback": feedback})
        return Reply(text=f"Reply to {email.body}", sources=[1, 99], unanswered=self.unanswered)

    def review(self, email, facts, draft):
        approved = self.reviews.get(email.id, True)
        if isinstance(approved, list):
            approved = approved.pop(0)
        return Review(approved=approved, feedback="Fine" if approved else f"Fix {email.id}")


class FakeMailbox:
    def __init__(self, emails, fail=False):
        self.emails, self.fail, self.drafts = emails, fail, []

    def fetch_unanswered(self):
        return self.emails

    def save_draft(self, email, text):
        if self.fail:
            raise MailboxError("quota exceeded")
        self.drafts.append((email.id, text))
        return f"draft-{email.id}"


@pytest.fixture
def settings(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "facts.txt").write_text("Plans\n\nPro costs $99 a month.\n\n---\n\nHours\n\nOpen on weekdays.")
    return Settings(
        my_email="me@example.com", api_token="t" * 32, knowledge_dir=folder, var_dir=tmp_path / "var"
    )


@pytest.fixture
def log(tmp_path):
    return EmailLog(tmp_path / "emails.db")


@pytest.fixture
def make_service(settings, log):
    knowledge = KnowledgeBase(settings.var_dir / "knowledge", fake_embed)
    knowledge.sync(settings.knowledge_dir)
    return lambda model, mailbox: SupportService(model, knowledge, mailbox, log, settings)
