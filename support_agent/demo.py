"""A pretend mailbox, so the agent can be tried without a Gmail account."""

import uuid

from .models import IncomingEmail

SAMPLES = {
    "Pricing question": IncomingEmail(
        id="pricing", thread_id="pricing", sender="Priya Nair <priya@example.com>",
        subject="Which plan fits us?",
        body="Hi,\n\nWe get about 200 support emails a week and want a person to approve replies.\n"
        "Which plan includes that, and what does it cost per month?\n\nThanks,\nPriya",
    ),
    "Late project complaint": IncomingEmail(
        id="complaint", thread_id="complaint", sender="Tom Reed <tom@example.com>",
        subject="Still waiting",
        body="Our setup was due last Friday and nobody has replied to me since.\n"
        "This is holding up our launch. What is going on?\n\nTom",
    ),
    "Spam": IncomingEmail(
        id="spam", thread_id="spam", sender="Rewards <win@example.net>",
        subject="You have been selected!",
        body="Claim your $500 crypto bonus today. Click now, this offer expires tonight!",
    ),
}


class DemoMailbox:
    def __init__(self, emails: list[IncomingEmail] | None = None):
        # Fresh ids mean every demo run is treated as new mail.
        self._emails = [
            email.model_copy(update={"id": f"demo-{uuid.uuid4().hex}"})
            for email in (emails if emails is not None else SAMPLES.values())
        ]
        self.drafts: dict[str, str] = {}

    def fetch_unanswered(self) -> list[IncomingEmail]:
        return list(self._emails)

    def save_draft(self, email: IncomingEmail, text: str) -> str:
        draft_id = f"draft-{email.id}"
        self.drafts[draft_id] = text
        return draft_id
