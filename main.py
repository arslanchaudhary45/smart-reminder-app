#!/usr/bin/env python3
"""Smart Reminder App — schedule reminders for assignments, events,
bills and other important activities. Data is stored in
``reminders.json`` next to this file.

Architecture
------------
This module is the **service layer**: pure typed functions that own
the data and the rules (``load_data`` / ``save_data`` plus
``add_reminder``, ``list_reminders``, ``due_reminders``,
``complete_reminder`` and ``delete_reminder``). They raise
:class:`ReminderError` on bad input or a missing reminder instead of
printing or exiting, so the command-line app and the Flask web app
(``app.py``) can both use them.

The ``cmd_*`` functions at the bottom are the thin command-line
wrappers: they turn parsed arguments into service calls and print
the results. ``app.py`` does the same for HTTP requests.

Usage examples:
    python3 main.py add --title "Pay electricity bill" --due "2026-11-30 18:00" --category bill
    python3 main.py list
    python3 main.py list --category assignment
    python3 main.py list --upcoming
    python3 main.py due --within-hours 48
    python3 main.py due --days 3
    python3 main.py complete 1
    python3 main.py dismiss 2
    python3 main.py delete 3
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

DATA_FILE = Path(__file__).resolve().parent / "reminders.json"
CATEGORIES = ("assignment", "event", "bill", "other")
DUE_FORMATS = ("%Y-%m-%d %H:%M", "%Y-%m-%d")
CATEGORY_BADGE = {"assignment": "indigo", "event": "amber",
                  "bill": "red", "other": "gray"}


class ReminderError(ValueError):
    """Raised when a reminder operation is invalid (bad input, missing item)."""


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------

def load_data() -> dict:
    """Load stored reminders, or return an empty store if none exists yet.

    A corrupted or malformed data file starts empty (with a warning
    on stderr) instead of crashing.
    """
    if not DATA_FILE.exists():
        return {"reminders": []}
    try:
        with DATA_FILE.open(encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError) as exc:
        print(f"Warning: could not read {DATA_FILE}: {exc}; starting "
              "with an empty store.", file=sys.stderr)
        return {"reminders": []}
    if not isinstance(data, dict):
        print(f"Warning: {DATA_FILE} is not a JSON object; starting "
              "with an empty store.", file=sys.stderr)
        return {"reminders": []}
    data.setdefault("reminders", [])
    return data


def save_data(data: dict) -> None:
    """Persist data (write then replace)."""
    tmp = DATA_FILE.with_suffix(".json.tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    tmp.replace(DATA_FILE)


# ---------------------------------------------------------------------------
# Parsing / validation helpers (raise ReminderError)
# ---------------------------------------------------------------------------

def parse_due(value: str | datetime) -> datetime:
    """Parse 'YYYY-MM-DD HH:MM' or plain 'YYYY-MM-DD' (midnight).

    A :class:`datetime` passes through unchanged. Raises
    :class:`ReminderError` on anything else. (``argparse`` treats a
    ``ValueError`` from a ``type=`` callable as an invalid value, so
    this doubles as the CLI due parser.)
    """
    if isinstance(value, datetime):
        return value
    if not isinstance(value, str):
        raise ReminderError(
            "due must be 'YYYY-MM-DD HH:MM' or 'YYYY-MM-DD', "
            f"e.g. '2026-11-30 18:00' (got {value!r})")
    for fmt in DUE_FORMATS:
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    raise ReminderError(
        "due must be 'YYYY-MM-DD HH:MM' or 'YYYY-MM-DD', "
        f"e.g. '2026-11-30 18:00' (got {value!r})")


def _validate_category(category: str) -> str:
    """Return ``category`` when it is allowed, else raise ReminderError."""
    if category not in CATEGORIES:
        raise ReminderError(
            f"Invalid category {category!r}: expected one of "
            f"{', '.join(CATEGORIES)}.")
    return category


def _validate_title(title: str) -> str:
    """Strip and validate a title; raises ReminderError when blank."""
    title = (title or "").strip()
    if not title:
        raise ReminderError("Title is required.")
    return title


def _parse_stored_due(reminder: dict) -> datetime:
    """Parse a stored reminder's ISO due value into a datetime."""
    return datetime.fromisoformat(reminder["due"])


# ---------------------------------------------------------------------------
# Derived state (pure helpers, no I/O)
# ---------------------------------------------------------------------------

def status_of(reminder: dict, now: datetime | None = None) -> tuple[str, str]:
    """Return ``(label, badge)`` describing a reminder's state at ``now``.

    Labels are ``"Completed"``, ``"OVERDUE"``, ``"Due soon"`` or
    ``"Pending"``; badges are the matching CSS badge classes.
    """
    now = now or datetime.now()
    if reminder.get("completed"):
        return "Completed", "green"
    due = _parse_stored_due(reminder)
    if due < now:
        return "OVERDUE", "red"
    if due <= now + timedelta(hours=24):
        return "Due soon", "amber"
    return "Pending", "gray"


def reminder_row(reminder: dict, now: datetime | None = None) -> dict:
    """Return a copy of ``reminder`` decorated for display.

    Adds ``due_display`` (``YYYY-MM-DD HH:MM``), ``status_label``,
    ``status_badge`` and ``category_badge``.
    """
    now = now or datetime.now()
    label, badge = status_of(reminder, now)
    due = _parse_stored_due(reminder)
    return {**reminder, "due_display": due.strftime("%Y-%m-%d %H:%M"),
            "status_label": label, "status_badge": badge,
            "category_badge": CATEGORY_BADGE.get(reminder["category"], "gray")}


def format_due(reminder: dict) -> str:
    """Return a reminder's stored due value."""
    return reminder["due"]


def show_reminder(reminder: dict, now: datetime) -> None:
    """Print one reminder in the command-line format."""
    due = _parse_stored_due(reminder)
    if reminder.get("completed"):
        status = "done"
    elif due < now:
        status = "OVERDUE"
    else:
        status = "pending"
    note = f" — {reminder['note']}" if reminder.get("note") else ""
    done = " [completed]" if reminder.get("completed") else ""
    print(f"  #{reminder['id']:<4} [{reminder['category']:<10}] "
          f"{reminder['title']} — due {due.strftime('%Y-%m-%d %H:%M')} "
          f"({status}){done}{note}")


def find_reminder(data: dict, reminder_id: int) -> dict | None:
    """Return the reminder with ``reminder_id``, or ``None`` when missing."""
    for reminder in data["reminders"]:
        if reminder["id"] == reminder_id:
            return reminder
    return None


def reminder_stats(now: datetime | None = None,
                   window_hours: float = 24) -> dict[str, int]:
    """Return ``{"pending", "overdue", "due_24h", "completed"}`` counts."""
    now = now or datetime.now()
    data = load_data()
    pending = [r for r in data["reminders"] if not r.get("completed")]
    completed = [r for r in data["reminders"] if r.get("completed")]
    return {
        "pending": len(pending),
        "overdue": sum(1 for r in pending
                       if _parse_stored_due(r) < now),
        "due_24h": sum(1 for r in pending
                       if now <= _parse_stored_due(r)
                       <= now + timedelta(hours=24)),
        "completed": len(completed),
    }


# ---------------------------------------------------------------------------
# Service operations (load, validate, mutate, save, return the result)
# ---------------------------------------------------------------------------

def add_reminder(title: str, due: str | datetime,
                 category: str = "other", note: str = "") -> dict:
    """Create a reminder, persist it and return it.

    ``due`` is a ``datetime`` or a ``'YYYY-MM-DD HH:MM'`` /
    ``'YYYY-MM-DD'`` string. Raises :class:`ReminderError` on a blank
    title, a bad due value or an unknown category.
    """
    title = _validate_title(title)
    due_dt = parse_due(due)
    category = _validate_category(category)
    data = load_data()
    reminder_id = max((r["id"] for r in data["reminders"]), default=0) + 1
    reminder = {
        "id": reminder_id,
        "title": title,
        "due": due_dt.strftime("%Y-%m-%dT%H:%M:%S"),
        "category": category,
        "note": (note or "").strip(),
        "completed": False,
        "created_at": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
        "completed_at": None,
    }
    data["reminders"].append(reminder)
    save_data(data)
    return reminder


def list_reminders(category: str | None = None, upcoming: bool = False,
                   all: bool = False, now: datetime | None = None,
                   completed_only: bool = False) -> list[dict]:
    """Return reminders, sorted by due date then id.

    By default only pending reminders are returned. ``upcoming``
    keeps only pending reminders due now or later; ``all`` includes
    completed ones; ``completed_only`` returns only completed ones.
    ``category`` filters by category. Raises :class:`ReminderError`
    on an unknown category.
    """
    now = now or datetime.now()
    if category is not None:
        _validate_category(category)
    reminders = list(load_data()["reminders"])
    if category:
        reminders = [r for r in reminders if r["category"] == category]
    if completed_only:
        reminders = [r for r in reminders if r.get("completed")]
    elif upcoming:
        reminders = [r for r in reminders
                     if not r.get("completed")
                     and _parse_stored_due(r) >= now]
    elif not all:
        reminders = [r for r in reminders if not r.get("completed")]
    reminders.sort(key=lambda r: (r["due"], r["id"]))
    return reminders


def due_reminders(within_hours: float = 24, days: float | None = None,
                  now: datetime | None = None) -> tuple[list[dict], list[dict]]:
    """Return ``(overdue, upcoming)`` pending reminders.

    ``upcoming`` covers the window starting at ``now``: ``days`` days
    when given, otherwise ``within_hours`` hours. Raises
    :class:`ReminderError` on a non-positive window.
    """
    now = now or datetime.now()
    if days is not None:
        if days <= 0:
            raise ReminderError("Window must be greater than 0.")
        window = timedelta(days=days)
    else:
        if within_hours <= 0:
            raise ReminderError("Window must be greater than 0.")
        window = timedelta(hours=within_hours)
    horizon = now + window
    pending = [r for r in load_data()["reminders"]
               if not r.get("completed")]
    overdue = [r for r in pending if _parse_stored_due(r) < now]
    upcoming = [r for r in pending
                if now <= _parse_stored_due(r) <= horizon]
    overdue.sort(key=lambda r: (r["due"], r["id"]))
    upcoming.sort(key=lambda r: (r["due"], r["id"]))
    return overdue, upcoming


def complete_reminder(reminder_id: int) -> dict:
    """Mark a reminder completed (stamping the time) and return it.

    Raises :class:`ReminderError` when the reminder is missing or
    already completed.
    """
    data = load_data()
    reminder = find_reminder(data, reminder_id)
    if reminder is None:
        raise ReminderError(f"No reminder with id {reminder_id}.")
    if reminder.get("completed"):
        raise ReminderError(f"Reminder #{reminder_id} was already completed.")
    reminder["completed"] = True
    reminder["completed_at"] = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    save_data(data)
    return reminder


def delete_reminder(reminder_id: int) -> dict:
    """Delete a reminder and return it.

    Raises :class:`ReminderError` when the reminder is missing.
    """
    data = load_data()
    reminder = find_reminder(data, reminder_id)
    if reminder is None:
        raise ReminderError(f"No reminder with id {reminder_id}.")
    data["reminders"] = [r for r in data["reminders"]
                         if r["id"] != reminder_id]
    save_data(data)
    return reminder


# ---------------------------------------------------------------------------
# Command-line wrappers (thin: arguments -> service -> printed output)
# ---------------------------------------------------------------------------

def cmd_add(args: argparse.Namespace) -> int:
    """Add a reminder from parsed CLI arguments."""
    try:
        reminder = add_reminder(args.title, args.due, args.category, args.note)
    except ReminderError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    due = _parse_stored_due(reminder)
    print(f"Reminder #{reminder['id']} added: {reminder['title']} — "
          f"due {due.strftime('%Y-%m-%d %H:%M')} [{reminder['category']}]")
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    """List reminders from parsed CLI arguments."""
    try:
        reminders = list_reminders(args.category, args.upcoming, args.all)
    except ReminderError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    now = datetime.now()
    if not reminders:
        print("No reminders found.")
        return 0
    print("Reminders:")
    for reminder in reminders:
        show_reminder(reminder, now)
    print(f"  ({len(reminders)} reminder(s))")
    return 0


def cmd_due(args: argparse.Namespace) -> int:
    """Show overdue and due-soon reminders from parsed CLI arguments."""
    try:
        overdue, upcoming = due_reminders(args.within_hours, args.days)
    except ReminderError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    now = datetime.now()
    if args.days is not None:
        window_label = f"{args.days:g} day(s)"
    else:
        window_label = f"{args.within_hours:g} hour(s)"
    if overdue:
        print("Overdue:")
        for reminder in overdue:
            show_reminder(reminder, now)
    else:
        print("Nothing overdue.")
    print()
    if upcoming:
        print(f"Due within the next {window_label}:")
        for reminder in upcoming:
            show_reminder(reminder, now)
    else:
        print(f"Nothing due within the next {window_label}.")
    return 0


def cmd_complete(args: argparse.Namespace) -> int:
    """Mark a reminder complete from parsed CLI arguments."""
    try:
        reminder = complete_reminder(args.id)
    except ReminderError as exc:
        message = str(exc)
        if "already completed" in message:
            print(message)
            return 0
        print(f"Error: {message}", file=sys.stderr)
        return 1
    print(f"Reminder #{args.id} completed: {reminder['title']}")
    return 0


def cmd_delete(args: argparse.Namespace) -> int:
    """Delete a reminder from parsed CLI arguments."""
    try:
        reminder = delete_reminder(args.id)
    except ReminderError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"Reminder #{args.id} deleted: {reminder['title']}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="reminders",
        description="Smart Reminder App: schedule reminders for assignments, "
                    "events, bills and other important activities.")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("add", help="Add a new reminder.")
    p.add_argument("--title", required=True, help="Reminder title")
    p.add_argument("--due", required=True, type=parse_due,
                   help="Due date/time: 'YYYY-MM-DD HH:MM' or 'YYYY-MM-DD'")
    p.add_argument("--category", choices=CATEGORIES, default="other",
                   help="Category (default: other)")
    p.add_argument("--note", default="", help="Optional note")
    p.set_defaults(func=cmd_add)

    p = sub.add_parser("list", help="List reminders (pending by default).")
    p.add_argument("--category", choices=CATEGORIES, default=None,
                   help="Only reminders in this category")
    p.add_argument("--upcoming", action="store_true",
                   help="Only pending reminders due now or in the future")
    p.add_argument("--all", action="store_true",
                   help="Include completed reminders")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("due", help="Show overdue reminders and ones due soon.")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--within-hours", type=float, default=24,
                       help="Window in hours (default: 24)")
    group.add_argument("--days", type=float, default=None,
                       help="Window in days instead of hours, e.g. --days 3")
    p.set_defaults(func=cmd_due)

    p = sub.add_parser("complete", help="Mark a reminder as completed.")
    p.add_argument("id", type=int, help="Reminder id, e.g. 1")
    p.set_defaults(func=cmd_complete)

    # "dismiss" is the same action under a friendlier name.
    p = sub.add_parser("dismiss", help="Dismiss a reminder (same as complete).")
    p.add_argument("id", type=int, help="Reminder id, e.g. 1")
    p.set_defaults(func=cmd_complete)

    p = sub.add_parser("delete", help="Delete a reminder permanently.")
    p.add_argument("id", type=int, help="Reminder id, e.g. 1")
    p.set_defaults(func=cmd_delete)

    return parser


def main(argv: list[str] | None = None) -> int:
    """Entry point for the command-line app."""
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
