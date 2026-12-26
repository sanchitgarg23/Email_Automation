"""Turning Gmail payloads into plain text, and replies into MIME messages."""

import base64
import html
import re
from email.message import EmailMessage
from email.utils import parseaddr

from bs4 import BeautifulSoup

from .models import IncomingEmail

MAX_BODY_CHARS = 20_000


def _charset(part: dict) -> str:
    for header in part.get("headers", []):
        if header["name"].lower() == "content-type":
            match = re.search(r'charset="?([\w.:-]+)', header["value"], re.I)
            if match:
                return match.group(1)
    return "utf-8"


def _decode(part: dict) -> str:
    data = part.get("body", {}).get("data", "")
    raw = base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))
    try:
        return raw.decode(_charset(part), errors="replace")
    except LookupError:  # the sender declared a charset that does not exist
        return raw.decode("utf-8", errors="replace")


def _find_text(part: dict, mime_type: str) -> str:
    if part.get("filename"):  # an attachment, not the message itself
        return ""
    if part.get("mimeType") == mime_type:
        return _decode(part)
    for child in part.get("parts", []):
        if text := _find_text(child, mime_type):
            return text
    return ""


def html_to_text(markup: str) -> str:
    soup = BeautifulSoup(markup, "html.parser")
    for tag in soup(["script", "style", "head"]):
        tag.decompose()
    return soup.get_text("\n")


def tidy(text: str) -> str:
    """Collapse stray whitespace while keeping line and paragraph breaks."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [re.sub(r"[^\S\n]+", " ", line).strip() for line in text.split("\n")]
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    if len(text) > MAX_BODY_CHARS:
        text = text[:MAX_BODY_CHARS] + "\n[message truncated]"
    return text


def extract_body(payload: dict) -> str:
    plain = tidy(_find_text(payload, "text/plain"))
    return plain or tidy(html_to_text(_find_text(payload, "text/html")))


def is_automated(headers: dict[str, str]) -> bool:
    """Newsletters, bounces and auto-replies. Answering these risks an endless loop."""
    if headers.get("auto-submitted", "no").lower() != "no":
        return True
    if "list-unsubscribe" in headers or headers.get("precedence", "").lower() in {"bulk", "list", "junk"}:
        return True
    local_part = parseaddr(headers.get("from", ""))[1].split("@")[0].lower()
    return bool(re.fullmatch(r"(no|do[-_.]?not)[-_.]?reply.*|mailer-daemon|postmaster", local_part))


def parse_message(message: dict) -> IncomingEmail:
    payload = message.get("payload", {})
    headers = {h["name"].lower(): h["value"] for h in payload.get("headers", [])}
    return IncomingEmail(
        id=message["id"],
        thread_id=message["threadId"],
        sender=headers.get("from", ""),
        reply_to=headers.get("reply-to", ""),
        subject=headers.get("subject", ""),
        body=extract_body(payload),
        message_id=headers.get("message-id", ""),
        references=headers.get("references", ""),
        automated=is_automated(headers),
    )


def build_reply(email: IncomingEmail, text: str) -> dict:
    """Build the body Gmail expects for a threaded reply."""

    def one_line(value: str) -> str:
        return " ".join(value.split())

    subject = one_line(email.subject)
    message = EmailMessage()
    message["To"] = one_line(email.reply_to or email.sender)
    message["Subject"] = subject if subject.lower().startswith("re:") else f"Re: {subject}".strip()
    if email.message_id:
        message["In-Reply-To"] = one_line(email.message_id)
        message["References"] = one_line(f"{email.references} {email.message_id}")
    message.set_content(text)
    message.add_alternative(
        '<div style="font-family:sans-serif;font-size:14px;line-height:1.6">'
        + html.escape(text).replace("\n", "<br>")
        + "</div>",
        subtype="html",
    )
    raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
    return {"raw": raw, "threadId": email.thread_id}
