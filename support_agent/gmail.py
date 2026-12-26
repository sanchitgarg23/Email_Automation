"""Gmail mailbox. It reads messages and saves drafts; it has no way to send."""

import os
import time
from email.utils import parseaddr

from google.auth.exceptions import GoogleAuthError, RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from .config import Settings
from .mime import build_reply, parse_message
from .models import IncomingEmail, MailboxError

SCOPES = ["https://www.googleapis.com/auth/gmail.modify"]


def _sign_in(settings: Settings) -> Credentials:
    token_path = settings.google_token
    creds = None
    if token_path.exists():
        creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)
    if creds and creds.valid:
        return creds
    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
        except RefreshError as error:
            if error.retryable:
                raise
            creds = None  # Google has ended this sign-in, so ask the user to sign in again
    else:
        creds = None
    if creds is None:
        if not settings.google_credentials.exists():
            raise MailboxError(
                f"{settings.google_credentials.name} is missing. Download an OAuth desktop client "
                "from Google Cloud Console and save it in the project root."
            )
        flow = InstalledAppFlow.from_client_secrets_file(str(settings.google_credentials), SCOPES)
        creds = flow.run_local_server(port=0)
    # The token grants mailbox access, so only the current user may read it.
    with os.fdopen(os.open(token_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as file:
        file.write(creds.to_json())
    token_path.chmod(0o600)
    return creds


class GmailMailbox:
    def __init__(self, settings: Settings, service=None):
        if not settings.my_email:
            raise MailboxError("Set MY_EMAIL so the agent can recognise your own messages.")
        self._my_address = settings.my_email.lower()
        self._lookback_seconds = settings.lookback_hours * 3600
        if service is None:
            try:
                service = build("gmail", "v1", credentials=_sign_in(settings))
            except (GoogleAuthError, OSError, ValueError) as error:
                raise MailboxError(f"Gmail sign-in failed: {error}") from error
        self._users = service.users()

    def _run(self, request, action: str, retries: int = 2) -> dict:
        try:
            return request.execute(num_retries=retries)
        except (HttpError, GoogleAuthError, OSError) as error:
            raise MailboxError(f"Could not {action}: {error}") from error

    def _list_all(self, resource, key: str, **query) -> list[dict]:
        items, token = [], None
        while True:
            page = self._run(resource.list(userId="me", pageToken=token, **query), f"list {key}")
            items += page.get(key, [])
            token = page.get("nextPageToken")
            if not token:
                return items

    def fetch_unanswered(self) -> list[IncomingEmail]:
        """The newest message of each recent inbox thread that is still waiting for a reply."""
        since = int(time.time()) - self._lookback_seconds
        recent = self._list_all(self._users.messages(), "messages", q=f"after:{since}")
        drafts = self._list_all(self._users.drafts(), "drafts")
        done = {draft["message"]["threadId"] for draft in drafts}

        waiting = []
        for item in recent:  # Gmail lists newest first
            if item["threadId"] in done:
                continue
            done.add(item["threadId"])
            message = self._run(
                self._users.messages().get(userId="me", id=item["id"], format="full"), "read a message"
            )
            if "INBOX" not in message.get("labelIds", []):
                continue
            email = parse_message(message)
            if parseaddr(email.sender)[1].lower() != self._my_address:
                waiting.append(email)
        return waiting

    def save_draft(self, email: IncomingEmail, text: str) -> str:
        body = {"message": build_reply(email, text)}
        # No automatic retry: a request that timed out may still have created the draft.
        draft = self._run(self._users.drafts().create(userId="me", body=body), "save the draft", retries=0)
        if not draft.get("id"):
            raise MailboxError("Gmail did not confirm the draft.")
        return draft["id"]
