from dataclasses import replace

import pytest
from google.auth.exceptions import RefreshError
from streamlit.testing.v1 import AppTest

from support_agent import gmail
from support_agent.config import ROOT
from support_agent.models import MailboxError


class FakeCredentials:
    valid, expired, refresh_token = False, True, "old"

    def __init__(self, error=None):
        self.error = error

    def refresh(self, request):
        if self.error:
            raise self.error

    def to_json(self):
        return "saved"


@pytest.fixture
def sign_in(settings, tmp_path, monkeypatch):
    settings = replace(settings, google_token=tmp_path / "token.json", google_credentials=tmp_path / "client.json")
    settings.google_token.write_text("old")
    settings.google_credentials.write_text("client")
    asked = []

    class FakeFlow:
        def run_local_server(self, port):
            asked.append(port)
            return FakeCredentials()

    monkeypatch.setattr(gmail.InstalledAppFlow, "from_client_secrets_file", lambda *_: FakeFlow())

    def run(error=None):
        monkeypatch.setattr(gmail.Credentials, "from_authorized_user_file", lambda *_: FakeCredentials(error))
        gmail._sign_in(settings)
        return len(asked), settings.google_token.read_text()

    return run


def test_expired_access_is_renewed_without_asking(sign_in):
    assert sign_in() == (0, "saved")


def test_ended_sign_in_asks_the_user_again(sign_in):
    assert sign_in(RefreshError("invalid_grant")) == (1, "saved")


def test_temporary_google_problem_keeps_the_saved_sign_in(sign_in):
    with pytest.raises(RefreshError):
        sign_in(RefreshError("server error", retryable=True))


def test_dashboard_shows_why_gmail_failed(settings, monkeypatch):
    def broken(settings):
        raise MailboxError("Gmail sign-in failed: example")

    monkeypatch.setattr("support_agent.service.open_gmail", broken)
    monkeypatch.setattr("support_agent.config.load_settings", lambda: replace(settings, knowledge_dir=ROOT / "data"))
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
    next(button for button in app.button if button.label == "Check Gmail now").click().run()
    assert not app.exception
    # A top-level error, not one inside the collapsed status box.
    assert "Gmail sign-in failed: example" in [e.value for e in app.main.error]
    assert not app.status[0].error
