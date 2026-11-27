#!/usr/bin/env python3
"""Smart Reminder App — web UI (Flask).

Thin routes only: each handler parses and validates its HTTP input,
calls one service function from :mod:`main`, then renders a page or
redirects. All rules (validation, statuses, due windows) live in
``main.py``; nothing about reminders is decided here.

Run it with:

    pip install -r requirements.txt
    python app.py

Then open http://127.0.0.1:5000 in your browser.
Set the PORT environment variable to use a different port.
The command-line app still works exactly as before: python3 main.py --help
"""

from __future__ import annotations

import os
import sys
from datetime import datetime

from flask import (
    Flask,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import main as reminders

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-only-key")

APP_NAME = "Smart Reminder App"
APP_TAGLINE = "Reminders for assignments, events, bills and other important activities"


@app.context_processor
def inject_globals() -> dict:
    """Make the app name and tagline available to every template."""
    return {"app_name": APP_NAME, "app_tagline": APP_TAGLINE}


def parse_due_field(value: str | None) -> datetime:
    """Parse a datetime-local form value ('YYYY-MM-DDTHH:MM') or a date.

    Raises :class:`reminders.ReminderError` on a missing/bad value.
    """
    value = (value or "").strip()
    if not value:
        raise reminders.ReminderError("Due date/time is required.")
    # datetime-local uses 'T'; the CLI accepts 'YYYY-MM-DD HH:MM' or a date.
    return reminders.parse_due(value.replace("T", " "))


def parse_window_hours(value: str | None) -> float:
    """Parse the due-soon window in hours; 24.0 when blank/invalid."""
    try:
        window = float(value or "24")
    except ValueError:
        return 24.0
    return window if window > 0 else 24.0


@app.route("/")
def index() -> str:
    """Dashboard: stats, overdue/due-soon sections and the reminder table."""
    now = datetime.now()
    category = request.args.get("category") or ""
    show = request.args.get("show", "pending")  # pending | all | completed
    window_hours = parse_window_hours(request.args.get("within_hours"))
    try:
        stats = reminders.reminder_stats(now, window_hours)
        overdue, due_soon = reminders.due_reminders(window_hours, now=now)
        if show == "all":
            rows = reminders.list_reminders(category or None, all=True, now=now)
        elif show == "completed":
            rows = reminders.list_reminders(category or None,
                                            completed_only=True, now=now)
        else:
            rows = reminders.list_reminders(category or None, now=now)
    except reminders.ReminderError as exc:
        flash(str(exc), "error")
        return redirect(url_for("index"))
    return render_template(
        "index.html",
        stats=stats,
        rows=[reminders.reminder_row(r, now) for r in rows],
        overdue=[reminders.reminder_row(r, now) for r in overdue],
        due_soon=[reminders.reminder_row(r, now) for r in due_soon],
        category=category, show=show,
        window_hours=window_hours,
        categories=reminders.CATEGORIES,
        now_display=now.strftime("%Y-%m-%d %H:%M"))


@app.route("/add", methods=["POST"])
def add():
    """Add a reminder from the dashboard form, then go back to the list."""
    try:
        due = parse_due_field(request.form.get("due"))
        reminder = reminders.add_reminder(
            request.form.get("title", ""), due,
            request.form.get("category", "other"),
            request.form.get("note", ""))
    except reminders.ReminderError as exc:
        flash(str(exc), "error")
        return redirect(url_for("index"))
    flash(f"Reminder #{reminder['id']} added: {reminder['title']!r} — due "
          f"{due.strftime('%Y-%m-%d %H:%M')} [{reminder['category']}].",
          "success")
    return redirect(url_for("index"))


def _complete(reminder_id: int, verb: str):
    """Mark a reminder complete/dismissed, then go back to the list."""
    try:
        reminder = reminders.complete_reminder(reminder_id)
    except reminders.ReminderError as exc:
        flash(str(exc), "error")
        return redirect(url_for("index"))
    flash(f"Reminder #{reminder_id} {verb}: {reminder['title']!r}.",
          "success")
    return redirect(url_for("index"))


@app.route("/complete/<int:reminder_id>", methods=["POST"])
def complete(reminder_id: int):
    """Mark a reminder done, then go back to the list."""
    return _complete(reminder_id, "completed")


@app.route("/dismiss/<int:reminder_id>", methods=["POST"])
def dismiss(reminder_id: int):
    """Dismiss a reminder (same as completing it), then go back."""
    return _complete(reminder_id, "dismissed")


@app.route("/delete/<int:reminder_id>", methods=["POST"])
def delete(reminder_id: int):
    """Delete a reminder, then go back to the list."""
    try:
        reminder = reminders.delete_reminder(reminder_id)
    except reminders.ReminderError as exc:
        flash(str(exc), "error")
        return redirect(url_for("index"))
    flash(f"Reminder #{reminder_id} deleted: {reminder['title']!r}.",
          "success")
    return redirect(url_for("index"))


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="127.0.0.1", port=port)
