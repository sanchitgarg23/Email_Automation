import pytest

from support_agent.log import MAX_RUNS, EmailLog
from support_agent.models import Category, ModelError, Status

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
    model = FakeModel({"id-1": Category.ENQUIRY, "id-2": Category.COMPLAINT}, reviews={"id-1": False})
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
    working = model.classify

    def outage(email):
        raise ModelError("bad key")

    model.classify = outage
    for _ in range(MAX_RUNS + 2):
        with pytest.raises(ModelError):
            service.process_inbox()
    assert log.recent() == []

    model.classify = working
    assert [r.status for r in service.process_inbox()] == [Status.DRAFTED] * 2


def test_outage_keeps_the_count_of_earlier_failures(make_service, log):
    email = make_email()
    make_service(FakeModel(crash_on={"id-1"}), FakeMailbox([email])).process_inbox()
    assert log.claim(email)
    log.release(email)
    assert log.counts()["failed"] == 1
