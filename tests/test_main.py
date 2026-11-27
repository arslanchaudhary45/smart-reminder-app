"""Unit tests for the Smart Reminder App service layer (main.py).

Run from the project folder with:

    pip install -r requirements-dev.txt
    pytest

Tests use a temporary data file (``main.DATA_FILE`` is pointed at
``tmp_path``), so they never touch the real ``reminders.json``.
"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

import main

NOW = datetime(2026, 11, 27, 12, 0)


@pytest.fixture(autouse=True)
def isolated_data_file(tmp_path, monkeypatch):
    """Point the service at a fresh temporary data file per test."""
    monkeypatch.setattr(main, "DATA_FILE", tmp_path / "reminders.json")


def test_add_reminder_defaults():
    """A new reminder gets an id, is pending, and stores its due time."""
    reminder = main.add_reminder("Pay bill", "2026-11-30 18:00", "bill")
    assert reminder["id"] == 1
    assert reminder["title"] == "Pay bill"
    assert reminder["due"] == "2026-11-30T18:00:00"
    assert reminder["category"] == "bill"
    assert reminder["completed"] is False
    assert reminder["completed_at"] is None


def test_add_reminder_date_only_and_datetime():
    """A plain date means midnight; a datetime passes through."""
    plain = main.add_reminder("Dated", "2026-12-01")
    assert plain["due"] == "2026-12-01T00:00:00"
    assert plain["category"] == "other"
    timed = main.add_reminder("Timed", datetime(2026, 12, 2, 9, 30),
                              "event", "note here")
    assert timed["due"] == "2026-12-02T09:30:00"
    assert timed["note"] == "note here"
    assert [r["id"] for r in main.list_reminders(all=True, now=NOW)] == [1, 2]


def test_add_reminder_rejects_bad_input():
    """Blank titles, bad dues and unknown categories are refused."""
    with pytest.raises(main.ReminderError, match="Title is required"):
        main.add_reminder("   ", "2026-11-30 18:00")
    with pytest.raises(main.ReminderError, match="due must be"):
        main.add_reminder("Test", "30/11/2026")
    with pytest.raises(main.ReminderError, match="due must be"):
        main.add_reminder("Test", "2026-13-01 10:00")
    with pytest.raises(main.ReminderError, match="due must be"):
        main.add_reminder("Test", "2026-11-30 25:00")
    with pytest.raises(main.ReminderError, match="Invalid category"):
        main.add_reminder("Test", "2026-11-30 18:00", "urgent")


def test_parse_due_formats():
    """Both due formats parse; anything else raises ReminderError."""
    assert main.parse_due("2026-11-30 18:00") == datetime(2026, 11, 30, 18, 0)
    assert main.parse_due("2026-11-30") == datetime(2026, 11, 30, 0, 0)
    with pytest.raises(main.ReminderError, match="due must be"):
        main.parse_due("tomorrow")


def test_list_reminders_default_pending_only():
    """Listing hides completed reminders unless --all is given."""
    main.add_reminder("One", "2026-11-28 10:00")
    main.add_reminder("Two", "2026-11-29 10:00")
    main.complete_reminder(2)
    assert [r["id"] for r in main.list_reminders(now=NOW)] == [1]
    assert [r["id"] for r in main.list_reminders(all=True, now=NOW)] == [1, 2]
    assert [r["id"] for r in main.list_reminders(completed_only=True,
                                                 now=NOW)] == [2]


def test_list_reminders_filters_and_sorts():
    """Category and upcoming filters work; results sort by due then id."""
    main.add_reminder("Late", "2026-11-20 10:00", "bill")
    main.add_reminder("Soon", "2026-11-28 10:00", "assignment")
    main.add_reminder("Later", "2026-12-05 10:00", "assignment")
    assert [r["id"] for r in main.list_reminders("assignment",
                                                 now=NOW)] == [2, 3]
    assert [r["id"] for r in main.list_reminders(upcoming=True,
                                                 now=NOW)] == [2, 3]
    assert [r["id"] for r in main.list_reminders("bill", now=NOW)] == [1]


def test_list_reminders_rejects_bad_category():
    """An unknown category filter raises."""
    with pytest.raises(main.ReminderError, match="Invalid category"):
        main.list_reminders("urgent", now=NOW)


def test_due_reminders_splits_overdue_and_upcoming():
    """due_reminders returns (overdue, upcoming) within the window."""
    main.add_reminder("Old", "2026-11-20 10:00")
    main.add_reminder("Soon", "2026-11-28 10:00")
    main.add_reminder("Far", "2026-12-20 10:00")
    main.add_reminder("Done overdue", "2026-11-20 10:00")
    main.complete_reminder(4)
    overdue, upcoming = main.due_reminders(48, now=NOW)
    assert [r["id"] for r in overdue] == [1]
    assert [r["id"] for r in upcoming] == [2]


def test_due_reminders_days_window_and_bad_window():
    """The days window works; a non-positive window raises."""
    main.add_reminder("In 3 days", "2026-11-30 12:00")
    main.add_reminder("In 5 days", "2026-12-02 12:00")
    _, upcoming = main.due_reminders(days=3, now=NOW)
    assert [r["id"] for r in upcoming] == [1]
    with pytest.raises(main.ReminderError, match="greater than 0"):
        main.due_reminders(0, now=NOW)
    with pytest.raises(main.ReminderError, match="greater than 0"):
        main.due_reminders(days=-1, now=NOW)


def test_complete_reminder_marks_done_and_stamps():
    """Completing sets completed and stamps the completion time."""
    main.add_reminder("Do it", "2026-11-28 10:00")
    reminder = main.complete_reminder(1)
    assert reminder["completed"] is True
    assert reminder["completed_at"] is not None


def test_complete_reminder_missing_or_already_done_raises():
    """Completing a missing or already-done reminder is an error."""
    with pytest.raises(main.ReminderError, match="No reminder with id 9"):
        main.complete_reminder(9)
    main.add_reminder("Do it", "2026-11-28 10:00")
    main.complete_reminder(1)
    with pytest.raises(main.ReminderError, match="already completed"):
        main.complete_reminder(1)


def test_delete_reminder_removes_and_missing_raises():
    """Deleting removes the reminder; a missing id is an error."""
    main.add_reminder("Gone", "2026-11-28 10:00")
    deleted = main.delete_reminder(1)
    assert deleted["title"] == "Gone"
    assert main.load_data() == {"reminders": []}
    with pytest.raises(main.ReminderError, match="No reminder with id 1"):
        main.delete_reminder(1)


def test_status_of_labels():
    """Status labels and badges cover done, overdue, due-soon, pending."""
    assert main.status_of({"completed": True, "due": "2026-11-20T10:00:00"},
                          NOW) == ("Completed", "green")
    assert main.status_of({"completed": False, "due": "2026-11-20T10:00:00"},
                          NOW) == ("OVERDUE", "red")
    assert main.status_of({"completed": False, "due": "2026-11-28T10:00:00"},
                          NOW) == ("Due soon", "amber")
    assert main.status_of({"completed": False, "due": "2026-12-20T10:00:00"},
                          NOW) == ("Pending", "gray")


def test_reminder_row_decorates():
    """reminder_row adds display fields without changing the stored data."""
    reminder = main.add_reminder("Soon", "2026-11-28 10:00", "bill")
    row = main.reminder_row(reminder, NOW)
    assert row["due_display"] == "2026-11-28 10:00"
    assert row["status_label"] == "Due soon"
    assert row["status_badge"] == "amber"
    assert row["category_badge"] == "red"
    assert reminder.get("due_display") is None


def test_reminder_stats_counts():
    """Stats count pending, overdue, due-in-24h and completed."""
    main.add_reminder("Old", "2026-11-20 10:00")
    main.add_reminder("Soon", "2026-11-27 18:00")
    main.add_reminder("Far", "2026-12-20 10:00")
    main.add_reminder("Done", "2026-11-20 10:00")
    main.complete_reminder(4)
    assert main.reminder_stats(NOW) == {
        "pending": 3, "overdue": 1, "due_24h": 1, "completed": 1}


def test_load_data_survives_corrupted_file(tmp_path, monkeypatch):
    """A corrupted reminders.json starts empty instead of crashing."""
    bad_file = tmp_path / "reminders.json"
    bad_file.write_text("{not json", encoding="utf-8")
    monkeypatch.setattr(main, "DATA_FILE", bad_file)
    assert main.load_data() == {"reminders": []}
    assert main.list_reminders(now=NOW) == []


def test_empty_store():
    """A fresh store has no reminders and no due items."""
    assert main.load_data() == {"reminders": []}
    assert main.list_reminders(now=NOW) == []
    assert main.due_reminders(24, now=NOW) == ([], [])
    assert main.reminder_stats(NOW) == {
        "pending": 0, "overdue": 0, "due_24h": 0, "completed": 0}
