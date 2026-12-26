"""Data shared between the mailbox, the agent and the log."""

from enum import StrEnum
from typing import Protocol

from pydantic import BaseModel, Field


class IncomingEmail(BaseModel):
    id: str
    thread_id: str
    sender: str
    subject: str = ""
    body: str = ""
    reply_to: str = ""
    # Not every message carries a Message-ID header, so it has to be optional.
    message_id: str = ""
    references: str = ""
    automated: bool = False


class Category(StrEnum):
    ENQUIRY = "product_enquiry"
    COMPLAINT = "customer_complaint"
    FEEDBACK = "customer_feedback"
    UNRELATED = "unrelated"


class Status(StrEnum):
    PROCESSING = "processing"
    DRAFTED = "drafted"
    SKIPPED = "skipped"
    NEEDS_HUMAN = "needs_human"
    FAILED = "failed"


class Classification(BaseModel):
    category: Category = Field(description="The single best category for the email")


class SearchPlan(BaseModel):
    questions: list[str] = Field(
        min_length=1, max_length=3, description="One to three standalone questions to look up"
    )


class Reply(BaseModel):
    text: str = Field(min_length=1, description="The complete reply, including greeting and sign-off")


class Review(BaseModel):
    approved: bool = Field(description="True only if the reply can go to the customer unchanged")
    feedback: str = Field(description="What must change, or a short reason for approval")


class Result(BaseModel):
    """What happened to one email."""

    email_id: str
    sender: str
    subject: str
    status: Status
    category: Category | None = None
    reason: str = ""
    draft: str = ""
    draft_id: str = ""


class MailboxError(RuntimeError):
    """The mail provider refused or failed a request."""


class ModelError(RuntimeError):
    """The model service cannot be used at all, for example because of a bad key or an outage."""


class Mailbox(Protocol):
    def fetch_unanswered(self) -> list[IncomingEmail]: ...

    def save_draft(self, email: IncomingEmail, text: str) -> str:
        """Save a draft reply and return its id. Raises MailboxError on failure."""
        ...
