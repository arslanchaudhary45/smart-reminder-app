# Smart Reminder App

Schedule reminders for assignments, events, bills, and important activities.

## Setup

```bash
cd smart-reminder-app
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Web app

```bash
cd smart-reminder-app
pip install -r requirements.txt
python app.py
```

Then open http://127.0.0.1:5000 in your browser. The web app has the same
features as the command line: a dashboard with pending / overdue / due in
24h / completed counts, overdue and due-soon sections, an add-reminder
form, and complete / dismiss / delete actions per reminder, with category
and due-window filters. Set the `PORT` environment variable to run on a
different port.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The tests in `tests/` cover the service layer in `main.py`: adding,
listing and filtering reminders, due/overdue windows, completing and
deleting reminders, status labels, validation errors and corrupted
data files.

## Architecture

- `main.py` — the service layer: reminder rules, validation and storage
  (typed functions, `ReminderError` on bad input). The `cmd_*` functions
  at the bottom are thin command-line wrappers around it.
- `app.py` — the Flask web UI: thin routes that validate HTTP input
  and call the service. No reminder rules live in the routes.
- `templates/` + `static/` — the web pages and the shared design
  system (same layout, colors and components as the other projects).
- `reminders.json` — the data file (created on first use).

## What it does

- Add a reminder with a title, due date/time, category
  (`assignment`, `event`, `bill`, `other`) and an optional note (`add`)
- List reminders, optionally filtered by category or to upcoming ones only
  (`list`)
- Show reminders due within the next N hours/days, plus overdue ones (`due`)
- Mark a reminder complete / dismiss it (`complete`, `dismiss`)
- Delete a reminder (`delete`)

Data is stored in `reminders.json` in this folder (created automatically on
first use). Python 3.12, standard library only — no third-party packages.

## How to run

```bash
cd smart-reminder-app
python3 main.py --help
```

## Example commands

```bash
# Add reminders
python3 main.py add --title "Submit CSE482 lab" --due "2026-11-28 23:59" --category assignment --note "Lab Assignment 3"
python3 main.py add --title "Pay electricity bill" --due "2026-11-30 18:00" --category bill
python3 main.py add --title "Family dinner" --due "2026-12-05 20:00" --category event

# List reminders (pending by default)
python3 main.py list
python3 main.py list --category assignment
python3 main.py list --upcoming
python3 main.py list --all        # include completed reminders

# What's due soon, and what's overdue
python3 main.py due --within-hours 48
python3 main.py due --days 3

# Complete / dismiss / delete (by id shown in list output)
python3 main.py complete 1
python3 main.py dismiss 2
python3 main.py delete 3
```

Due dates accept `YYYY-MM-DD HH:MM` or a plain `YYYY-MM-DD` (midnight).
`list` hides completed reminders unless `--all` is given.
