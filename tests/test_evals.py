import json
import re

import groq
import httpx
import pytest
from langchain_core.messages import AIMessage, HumanMessage

from evals.chat import RecordingChat, Usage
from evals.data import HERE, Example, all_sections, load_examples, save_examples, section_title
from evals.judge import Judge
from evals.score import Outcome, Rate, compare, report, score
from support_agent.models import Category, Status


def example(number, category=Category.ENQUIRY, facts=(), needs_human=False):
    return Example(
        id=f"e{number}", split="dev", sender="a@example.com", subject="S", body="B",
        category=category, facts=list(facts), needs_human=needs_human,
    )


def outcome(number, **values):
    return Outcome(**{"id": f"e{number}", "status": Status.DRAFTED, "category": Category.ENQUIRY} | values)


def test_dataset_is_consistent():
    examples = load_examples()
    assert (len(load_examples("dev")), len(load_examples("test"))) == (100, 50)
    assert len({e.id for e in examples}) == len({e.body for e in examples}) == 150
    titles = {section_title(s) for s in all_sections()}
    assert all(set(e.facts) <= titles for e in examples)
    assert titles <= {fact for e in examples for fact in e.facts}


def test_order_numbers_belong_to_their_senders():
    orders = {o["id"]: o["customer"] for o in json.loads((HERE / "orders.json").read_text())}
    for e in load_examples():
        for number in re.findall(r"JP-\d+", e.body):
            assert e.sender.startswith(orders[number]), e.id


def test_saving_labels_round_trips(tmp_path):
    path = tmp_path / "emails.jsonl"
    save_examples(load_examples(), path)
    assert load_examples(path=path) == load_examples()
    assert path.read_text() == (HERE / "emails.jsonl").read_text()


def test_scores():
    examples = [
        example(1, facts=["A", "B"]), example(2, facts=["A"]),
        example(3, Category.COMPLAINT, ["A"], needs_human=True), example(4, needs_human=True), example(5),
    ]
    outcomes = {o.id: o for o in [
        outcome(1, found=["A", "B", "C"], unsupported=[], cost=0.01, seconds=1),
        outcome(2, found=["C"], unsupported=["x"], cost=0.03, seconds=2),
        outcome(3, unsupported=None, cost=0.0, seconds=3),
        outcome(4, status=Status.NEEDS_HUMAN, found=["C"], cost=0.0, seconds=4),
        outcome(5, status=Status.FAILED, category=None, cost=0.0, seconds=50),
    ]}
    s = score(examples, outcomes)
    assert s["category_correct"] == Rate(hits=3, total=5)  # the crash and the mislabelled complaint are wrong
    assert s["facts_found"] == Rate(hits=1, total=3)  # not searching counts as not finding
    assert s["facts_found_when_searched"] == Rate(hits=1, total=2)
    assert s["drafts_with_unsupported_claims"] == Rate(hits=1, total=2)
    assert s["drafts_not_judged"] == 1
    assert s["missed_handoffs"] == Rate(hits=1, total=2)
    assert s["needless_handoffs"] == Rate(hits=0, total=3)
    assert s["cost_per_email"] == pytest.approx(0.008)
    assert (s["median_seconds"], s["p95_seconds"]) == (3, 50)


def test_interval_matches_known_values():
    low, high = Rate(hits=8, total=10).interval
    assert (round(low, 3), round(high, 3)) == (0.490, 0.943)


def test_partial_report_says_so():
    text = report("dev", [example(1), example(2)], {"e1": outcome(1)}, "m", "j")
    assert "Partial run: 1 of 2" in text
    assert "checked by a person: 0 of 2" in text


def test_report_lists_unsearched_facts_and_missed_handoffs():
    text = report("dev", [example(1, facts=["A"], needs_human=True)], {"e1": outcome(1)}, "m", "j")
    assert "never searched for: A" in text
    assert "needed a person but was drafted" in text


def test_comparison_uses_only_shared_emails():
    examples = [example(n, needs_human=True) for n in (1, 2, 3)]
    before = {"e1": outcome(1), "e2": outcome(2)}
    after = {"e2": outcome(2, status=Status.NEEDS_HUMAN), "e3": outcome(3)}
    text = compare(examples, before, after)
    assert "same 1 of 3" in text
    assert "| Should have gone to a person but did not | 1 of 1 (100%) | 0 of 1 (0%) |" in text


class FakeChat:
    def __init__(self, *answers):
        self.answers, self.calls = list(answers), 0

    def invoke(self, messages):
        self.calls += 1
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        usage = {"prompt_tokens": 1_000_000, "completion_tokens": 1_000_000, "total_time": 0.5}
        return AIMessage(answer, response_metadata={"token_usage": usage})


def rate_limit(seconds):
    request = httpx.Request("POST", "https://example.com")
    response = httpx.Response(429, headers={"retry-after": str(seconds)}, request=request)
    return groq.RateLimitError("slow down", response=response, body=None)


def test_answers_are_reused_and_usage_still_counted(tmp_path):
    chat = FakeChat("hi")
    for _ in range(2):
        recording = RecordingChat(chat, "openai/gpt-oss-120b", 0.1, tmp_path)
        assert recording.invoke([HumanMessage("q")]).content == "hi"
        assert recording.usage == Usage(1, 1_000_000, 1_000_000, 0.5)
        assert recording.usage.cost("openai/gpt-oss-120b") == pytest.approx(1.04)
    assert chat.calls == 1


def test_short_limits_are_waited_out_and_daily_limits_stop(tmp_path):
    waits = []
    chat = RecordingChat(FakeChat(rate_limit(5), "ok", rate_limit(4000)), "m", 0, tmp_path, waits.append)
    assert chat.invoke([HumanMessage("a")]).content == "ok"
    assert waits == [6]
    with pytest.raises(groq.RateLimitError):
        chat.invoke([HumanMessage("b")])
    assert len(list(tmp_path.iterdir())) == 1


def test_judge_ignores_printed_reasoning():
    chat = FakeChat('<think>maybe {"unsupported": ["no"]}</think>{"unsupported": ["free lead test"]}')
    assert Judge(chat, ["## Mugs"]).unsupported_claims("q", "r") == ["free lead test"]
