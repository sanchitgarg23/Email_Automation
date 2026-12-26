"""Uses the real embedding model, which is downloaded on first use (about 80 MB)."""

import pytest

from support_agent.config import ROOT
from support_agent.knowledge import KnowledgeBase


@pytest.fixture(scope="module")
def knowledge(tmp_path_factory):
    knowledge = KnowledgeBase(tmp_path_factory.mktemp("index"))
    knowledge.sync(ROOT / "data")
    return knowledge


@pytest.mark.parametrize("question, price", [
    ("What does the Pro plan cost?", "$99/month"),
    ("How much is the Starter plan?", "$49/month"),
])
def test_price_question_finds_the_price(knowledge, question, price):
    assert any(price in passage.text for passage in knowledge.search(question, 3))
