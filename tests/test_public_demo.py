import sys
from datetime import date

import pytest
from streamlit.testing.v1 import AppTest

from public_demo.limits import RUNS_PER_VISIT, DailyBudget
from support_agent.config import ROOT
from support_agent.models import ModelError

from .conftest import FakeModel

PAGE = str(ROOT / "public_demo" / "app.py")


@pytest.fixture
def live(monkeypatch):
    monkeypatch.setenv("DEMO_LIVE", "true")
    monkeypatch.setenv("GROQ_API_KEY", "test")
    monkeypatch.setattr("support_agent.llm.GroqSupportModel", lambda settings: FakeModel())


def send(app, message="How much is delivery?"):
    app.text_area[0].set_value(message)
    return app.button[0].click().run()


def test_every_saved_example_opens_without_a_key(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "")
    app = AppTest.from_file(PAGE, default_timeout=30).run()
    for option in app.selectbox[0].options:
        app.selectbox[0].set_value(option).run()
        assert not app.exception
    assert not app.button  # live runs are off by default


def test_page_never_loads_gmail_or_the_email_log(live, monkeypatch):
    for name in ("support_agent.gmail", "support_agent.log", "support_agent.service"):
        monkeypatch.delitem(sys.modules, name, raising=False)
    app = send(AppTest.from_file(PAGE, default_timeout=60).run())
    assert not app.exception
    assert any("reply ready" in s.value for s in app.success)
    assert not {"support_agent.gmail", "support_agent.log", "support_agent.service"} & sys.modules.keys()


def test_each_visitor_has_a_limit(live):
    app = AppTest.from_file(PAGE, default_timeout=60).run()
    for _ in range(RUNS_PER_VISIT):
        app = send(app)
    assert app.run().button[0].disabled


def test_visitors_do_not_see_internal_errors(live, monkeypatch):
    def broken(settings):
        raise ModelError("secret detail")

    monkeypatch.setattr("support_agent.llm.GroqSupportModel", broken)
    app = send(AppTest.from_file(PAGE, default_timeout=60).run())
    assert "not available" in app.error[0].value
    assert "secret detail" not in str(app)


def test_daily_budget_runs_out_and_resets():
    day = [date(2026, 1, 1)]
    budget = DailyBudget(2, lambda: day[0])
    assert [budget.take() for _ in range(3)] == [True, True, False]
    day[0] = date(2026, 1, 2)
    assert budget.take()
