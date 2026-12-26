import sqlite3

import pytest

from support_agent.graph import FACT_NOTE
from support_agent.log import MAX_RUNS, EmailLog
from support_agent.models import Category, ModelError, Risk, Status

from .conftest import FakeMailbox, FakeModel, make_email


def test_enquiry_is_researched_and_drafted(make_service, log):
    model, mailbox = FakeModel(), FakeMailbox([make_email()])
    [result] = make_service(model, mailbox).process_inbox()

    assert mailbox.drafts == [("id-1", "Reply to Body 1")]
    assert any("$99" in fact for fact in model.writes[0]["facts"])
    # The old dashboard showed blank drafts because the result left these out.
    assert (result.status, result.draft, result.sender) == (
        Status.DRAFTED, "Reply to Body 1", "customer1@example.com",
    )
    assert log.recent() == [result]


def test_nothing_carries_over_between_customers(make_service):
    emails = [make_email(1, body="SECRET"), make_email(2)]
    model = FakeModel({"id-1": Category.ENQUIRY, "id-2": Category.FEEDBACK}, reviews={"id-1": False})
    results = make_service(model, FakeMailbox(emails)).process_inbox()

    second = [write for write in model.writes if write["id"] == "id-2"]
    assert second == [{"id": "id-2", "facts": [], "previous": "", "feedback": ""}]
    assert results[1].status is Status.DRAFTED


def test_each_email_gets_its_full_number_of_tries(make_service, settings):
    model = FakeModel(reviews={"id-1": False, "id-2": False})
    make_service(model, FakeMailbox([make_email(1), make_email(2)])).process_inbox()
    ids = [write["id"] for write in model.writes]
    assert ids == ["id-1"] * settings.max_drafts + ["id-2"] * settings.max_drafts


def test_rewrite_receives_the_previous_draft_and_feedback(make_service):
    model = FakeModel(reviews={"id-1": [False, True]})
    [result] = make_service(model, FakeMailbox([make_email()])).process_inbox()
    assert result.status is Status.DRAFTED
    assert model.writes[1]["previous"] == "Reply to Body 1"
    assert model.writes[1]["feedback"] == "Fix id-1"


def test_email_that_never_passes_review_goes_to_a_person(make_service, log):
    mailbox = FakeMailbox([make_email()])
    [result] = make_service(FakeModel(reviews={"id-1": False}), mailbox).process_inbox()
    assert result.status is Status.NEEDS_HUMAN
    assert "Fix id-1" in result.reason
    assert result.draft and not mailbox.drafts
    assert log.counts()["needs_human"] == 1


def test_fifty_emails_in_one_batch(make_service):
    mailbox = FakeMailbox([make_email(n) for n in range(50)])
    results = make_service(FakeModel(), mailbox).process_inbox()
    assert [r.status for r in results] == [Status.DRAFTED] * 50
    assert len(mailbox.drafts) == 50


def test_gmail_failure_is_reported_not_hidden(make_service):
    [result] = make_service(FakeModel(), FakeMailbox([make_email()], fail=True)).process_inbox()
    assert result.status is Status.FAILED
    assert "quota exceeded" in result.reason
    assert result.draft_id == ""


def test_one_broken_email_does_not_stop_the_others(make_service):
    mailbox = FakeMailbox([make_email(1), make_email(2)])
    results = make_service(FakeModel(crash_on={"id-1"}), mailbox).process_inbox()
    assert [r.status for r in results] == [Status.FAILED, Status.DRAFTED]


def test_finished_email_is_not_handled_again(make_service):
    model = FakeModel()
    service = make_service(model, FakeMailbox([make_email()]))
    assert len(service.process_inbox()) == 1
    assert service.process_inbox() == []
    assert len(model.writes) == 1


def test_failed_email_is_retried_a_limited_number_of_times(make_service):
    service = make_service(FakeModel(crash_on={"id-1"}), FakeMailbox([make_email()]))
    assert sum(len(service.process_inbox()) for _ in range(MAX_RUNS + 3)) == MAX_RUNS


def test_two_scans_cannot_claim_the_same_email(tmp_path):
    first, second = EmailLog(tmp_path / "x.db"), EmailLog(tmp_path / "x.db")
    assert first.claim(make_email())
    assert not second.claim(make_email())


def test_abandoned_email_is_picked_up_again(log, monkeypatch):
    assert log.claim(make_email())
    monkeypatch.setattr("support_agent.log.STALE_SECONDS", -1)
    assert log.claim(make_email())


def test_unrelated_and_automated_email_is_skipped(make_service):
    emails = [make_email(1), make_email(2, automated=True)]
    mailbox = FakeMailbox(emails)
    results = make_service(FakeModel(Category.UNRELATED), mailbox).process_inbox()
    assert [r.status for r in results] == [Status.SKIPPED] * 2
    assert not mailbox.drafts


def test_email_without_text_goes_to_a_person(make_service):
    [result] = make_service(FakeModel(), FakeMailbox([make_email(body="")])).process_inbox()
    assert result.status is Status.NEEDS_HUMAN


def test_model_outage_stops_the_scan_without_using_up_tries(make_service, log):
    model, mailbox = FakeModel(), FakeMailbox([make_email(1), make_email(2)])
    service = make_service(model, mailbox)
    working = model.triage

    def outage(email):
        raise ModelError("bad key")

    model.triage = outage
    for _ in range(MAX_RUNS + 2):
        with pytest.raises(ModelError):
            service.process_inbox()
    assert log.recent() == []

    model.triage = working
    assert [r.status for r in service.process_inbox()] == [Status.DRAFTED] * 2


def test_outage_keeps_the_count_of_earlier_failures(make_service, log):
    email = make_email()
    make_service(FakeModel(crash_on={"id-1"}), FakeMailbox([email])).process_inbox()
    assert log.claim(email)
    log.release(email)
    assert log.counts()["failed"] == 1


def test_complaint_is_researched(make_service):
    model = FakeModel(Category.COMPLAINT)
    [result] = make_service(model, FakeMailbox([make_email()])).process_inbox()
    assert model.writes[0]["facts"]
    assert result.status is Status.DRAFTED


def test_risky_email_goes_to_a_person_with_a_suggestion(make_service):
    mailbox = FakeMailbox([make_email()])
    [result] = make_service(FakeModel(Category.COMPLAINT, risk=Risk.SAFETY), mailbox).process_inbox()
    assert result.status is Status.NEEDS_HUMAN
    assert "injury or safety" in result.reason
    assert result.draft and not mailbox.drafts


def test_question_without_an_answer_goes_to_a_person(make_service):
    mailbox = FakeMailbox([make_email()])
    [result] = make_service(FakeModel(unanswered=["Is it nut free?"]), mailbox).process_inbox()
    assert result.status is Status.NEEDS_HUMAN
    assert "Is it nut free?" in result.reason
    assert not mailbox.drafts


def test_feedback_is_not_held_back_by_open_questions(make_service):
    model = FakeModel(Category.FEEDBACK, unanswered=["Will you sell a smaller pan?"])
    [result] = make_service(model, FakeMailbox([make_email()])).process_inbox()
    assert result.status is Status.DRAFTED


def test_only_real_facts_can_be_cited(make_service, log):
    [result] = make_service(FakeModel(), FakeMailbox([make_email()])).process_inbox()
    assert len(result.sources) == 1  # the model also cited fact 99, which does not exist
    assert log.recent()[0].sources == result.sources


def test_older_log_is_upgraded(tmp_path):
    path = tmp_path / "old.db"
    EmailLog(path).claim(make_email())
    with sqlite3.connect(path) as db:
        db.execute("ALTER TABLE emails DROP COLUMN sources")
    assert EmailLog(path).recent()[0].sources == []


@pytest.mark.parametrize("note", ["(see fact 1)", "(fact 2)", "(Fact [1])", "(facts 1 and 2)", "[3]", "[Fact 6]"])
def test_fact_numbers_are_removed(note):
    assert FACT_NOTE.sub("", f"It costs £32 {note}.") == "It costs £32."


@pytest.mark.parametrize("text", ["It costs £8 (3 days).", "In fact, 20 is enough.", "Order JP-1001 (two mugs)."])
def test_ordinary_text_is_left_alone(text):
    assert FACT_NOTE.sub("", text) == text


def test_draft_that_still_mentions_a_fact_number_is_rewritten(make_service):
    email = make_email(body="as fact 2 says")  # the fake model repeats the body in its reply
    model, mailbox = FakeModel(), FakeMailbox([email])
    [result] = make_service(model, mailbox).process_inbox()
    assert "fact numbers" in model.writes[1]["feedback"]
    assert result.status is Status.NEEDS_HUMAN
    assert not mailbox.drafts
