from datetime import date

import pytest

from alerting.credential_expiry import check, format_report, load_registry, should_ping

TODAY = date(2026, 12, 1)


def _e(expires, name="tok"):
    return {"id": name, "name": name, "expires": expires, "renew": "see docs"}


def test_far_future_not_due_and_null_untracked():
    due, untracked = check([_e("2027-06-01", "far"), _e(None, "nodate")], TODAY)
    assert due == []
    assert untracked == ["nodate"]


def test_within_window_and_expired_are_due_sorted():
    due, _ = check([_e("2026-12-10", "soon"), _e("2026-11-25", "dead")], TODAY)
    assert [(e["name"], e["days_left"]) for e in due] == [("dead", -6), ("soon", 9)]


@pytest.mark.parametrize("days,expected", [(14, True), (7, True), (1, True), (0, True),
                                           (-3, True), (9, False), (13, False)])
def test_ping_only_on_milestones_or_overdue(days, expected):
    assert should_ping([{"days_left": days}]) is expected


def test_bad_date_fails_loud():
    with pytest.raises(ValueError):
        check([_e("2026-13-40")], TODAY)


def test_report_wording():
    due, untracked = check([_e("2026-11-30", "lb"), _e(None, "pat")], TODAY)
    text = format_report(due, untracked, TODAY)
    assert "lb: EXPIRED 1 day(s) ago" in text
    assert "not tracked" in text and "pat" in text


def test_repo_registry_is_valid():
    # The committed registry must parse and carry dates only (no secret-ish keys).
    entries = load_registry()
    check(entries, TODAY)
    for e in entries:
        assert set(e) <= {"id", "name", "expires", "renew"}
