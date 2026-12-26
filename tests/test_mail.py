import base64
from email import message_from_bytes, policy

import pytest
from googleapiclient.errors import HttpError
from httplib2 import Response

from support_agent.gmail import GmailMailbox
from support_agent.mime import build_reply, extract_body, parse_message, tidy
from support_agent.models import MailboxError

from .conftest import make_email


def part(mime_type, text, charset="utf-8", **extra):
    data = base64.urlsafe_b64encode(text.encode(charset)).decode().rstrip("=")
    headers = [{"name": "Content-Type", "value": f"{mime_type}; charset={charset}"}]
    return {"mimeType": mime_type, "headers": headers, "body": {"data": data}, **extra}


def message(number, sender="customer@example.com", labels=("INBOX",), **headers):
    payload = part("text/plain", f"Body {number}")
    payload["headers"] += [{"name": "From", "value": sender}]
    payload["headers"] += [{"name": k.replace("_", "-"), "value": v} for k, v in headers.items()]
    return {"id": f"m{number}", "threadId": f"t{number}", "labelIds": list(labels), "payload": payload}


def read_reply(email, text):
    raw = build_reply(email, text)["raw"]
    return message_from_bytes(base64.urlsafe_b64decode(raw), policy=policy.default)


def test_line_breaks_survive_cleaning():
    assert tidy("My order is late\r\nPlease   help\n\n\n\nTom") == "My order is late\nPlease help\n\nTom"


def test_plain_text_is_preferred_and_attachments_ignored():
    payload = {"mimeType": "multipart/mixed", "parts": [
        part("text/plain", "attached log", filename="log.txt"),
        {"mimeType": "multipart/alternative", "parts": [part("text/html", "<p>rich</p>"), part("text/plain", "plain")]},
    ]}
    assert extract_body(payload) == "plain"


def test_html_only_message():
    assert extract_body(part("text/html", "<style>x{}</style><p>Hello</p><p>there</p>")) == "Hello\nthere"


@pytest.mark.parametrize("charset", ["iso-8859-1", "utf-8"])
def test_declared_charset_is_used(charset):
    assert extract_body(part("text/plain", "café", charset)) == "café"


def test_missing_message_id_is_allowed():
    assert parse_message(message(1)).message_id == ""


@pytest.mark.parametrize("headers", [
    {"Auto_Submitted": "auto-replied"}, {"List_Unsubscribe": "<mailto:x@example.com>"},
    {"Precedence": "bulk"}, {"sender": "No Reply <no-reply@example.com>"},
])
def test_automated_mail_is_recognised(headers):
    assert parse_message(message(1, **headers)).automated


def test_ordinary_mail_is_not_marked_automated():
    assert not parse_message(message(1, sender="Noreen <noreen@example.com>")).automated


def test_reply_is_threaded_and_escaped():
    email = make_email(subject="Help", references="<0@example.com>", reply_to="team@example.com")
    reply = read_reply(email, "1 < 2\nBye")
    assert reply["To"] == "team@example.com"
    assert reply["Subject"] == "Re: Help"
    assert reply["In-Reply-To"] == "<1@example.com>"
    assert reply["References"] == "<0@example.com> <1@example.com>"
    assert "1 < 2" in reply.get_body(["plain"]).get_content()
    assert "1 &lt; 2<br>Bye" in reply.get_body(["html"]).get_content()


def test_subject_cannot_inject_headers():
    reply = read_reply(make_email(subject="Hi\r\nBcc: victim@example.com"), "x")
    assert reply["Bcc"] is None


class Call:
    def __init__(self, result):
        self.result = result

    def execute(self, num_retries=0):
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


class FakeGmailApi:
    """Stands in for Google's client. One listed message per page, to exercise paging."""

    def __init__(self, messages, drafted=(), create=None):
        self.items, self.drafted, self.create_result = messages, drafted, create

    def users(self):
        return self

    def messages(self):
        api = self

        class Messages:
            def list(self, userId, pageToken=None, q=""):
                index = int(pageToken or 0)
                page = {"messages": [{k: m[k] for k in ("id", "threadId")} for m in api.items[index:index + 1]]}
                return Call(page | ({"nextPageToken": str(index + 1)} if index + 1 < len(api.items) else {}))

            def get(self, userId, id, format):
                return Call(next(m for m in api.items if m["id"] == id))

        return Messages()

    def drafts(self):
        api = self

        class Drafts:
            def list(self, userId, pageToken=None):
                return Call({"drafts": [{"id": "d", "message": {"threadId": t}} for t in api.drafted]})

            def create(self, userId, body):
                return Call(api.create_result)

        return Drafts()


def test_only_threads_waiting_for_a_reply_are_returned(settings):
    answered = message(2, sender="Me <ME@example.com>", labels=("SENT", "INBOX"))
    older = message(3) | {"threadId": "t2"}
    api = FakeGmailApi([message(1), answered, older, message(4), message(5, labels=())], drafted=["t4"])
    assert [email.id for email in GmailMailbox(settings, api).fetch_unanswered()] == ["m1"]


def test_similar_address_is_not_mistaken_for_mine(settings):
    api = FakeGmailApi([message(1, sender="some@example.com")])
    assert len(GmailMailbox(settings, api).fetch_unanswered()) == 1


def test_gmail_error_is_raised(settings):
    api = FakeGmailApi([], create=HttpError(Response({"status": 403}), b"{}"))
    with pytest.raises(MailboxError):
        GmailMailbox(settings, api).save_draft(make_email(), "x")


def test_draft_id_is_returned(settings):
    assert GmailMailbox(settings, FakeGmailApi([], create={"id": "d1"})).save_draft(make_email(), "x") == "d1"
