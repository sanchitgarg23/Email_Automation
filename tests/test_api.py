from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from support_agent.api import create_app
from support_agent.models import MailboxError

from .conftest import FakeMailbox, FakeModel, make_email


@pytest.fixture
def client(settings, make_service):
    service = make_service(FakeModel(), FakeMailbox([make_email()]))
    return TestClient(create_app(settings, lambda _: service))


@pytest.mark.parametrize("method, path", [("POST", "/inbox/scan"), ("GET", "/emails"), ("GET", "/stats")])
@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer wrong"}])
def test_private_routes_need_the_token(client, method, path, headers):
    assert client.request(method, path, headers=headers).status_code == 401


def test_scan_with_token(client, settings):
    response = client.post("/inbox/scan", headers={"Authorization": f"Bearer {settings.api_token}"})
    assert response.status_code == 200
    assert response.json()[0]["status"] == "drafted"


def test_health_reveals_nothing_personal(client):
    assert client.get("/health").json() == {"status": "ok"}


@pytest.mark.parametrize("token", ["", "short"])
def test_api_refuses_to_start_without_a_strong_token(settings, token):
    with pytest.raises(ValueError, match="API_TOKEN"):
        create_app(replace(settings, api_token=token))


def test_gmail_outage_returns_502(settings):
    def broken(_):
        raise MailboxError("offline")

    client = TestClient(create_app(settings, broken))
    response = client.post("/inbox/scan", headers={"Authorization": f"Bearer {settings.api_token}"})
    assert response.status_code == 502
