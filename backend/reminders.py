"""Reminders for appointments and daily work.

* ``build_reminders`` turns a user's data into a list shown in the app's notification bell.
* ``start_email_loop`` e-mails the same reminders (needs SMTP, see mailer.py): one note about each
  appointment in the next 24 hours, and one morning digest of the day's work for each patient.

"Daily work" means: today's appointments (staff and patients), homework due or overdue, the daily
check-in not yet done, and the medications to take today. Times use ``APP_TIMEZONE`` (default
Asia/Kolkata) because appointments are stored as plain local date and time.
"""
import logging
import os
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from backend import mailer

log = logging.getLogger(__name__)

LOOP_SECONDS = 15 * 60
DIGEST_HOUR = 8  # local hour of the morning digest (sent any time after this, once a day)
INACTIVE = {"cancelled", "canceled", "completed", "done", "no-show"}


def local_tz():
    name = os.getenv("APP_TIMEZONE", "Asia/Kolkata")
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(name)
    except Exception:  # missing tz database: fall back to a fixed +05:30
        return timezone(timedelta(hours=5, minutes=30)) if name == "Asia/Kolkata" else timezone.utc


def now_local() -> datetime:
    return datetime.now(local_tz())


def appointment_start(appt: Dict[str, Any]) -> Optional[datetime]:
    date = (appt.get("appointment_date") or "").strip()
    clock = (appt.get("appointment_time") or "").strip()[:5]
    try:
        return datetime.strptime(f"{date} {clock}", "%Y-%m-%d %H:%M").replace(tzinfo=local_tz())
    except ValueError:
        return None


def _when(start: datetime, now: datetime) -> str:
    minutes = int((start - now).total_seconds() // 60)
    if minutes < 0:
        return "started" if minutes > -60 else "earlier today"
    if minutes < 60:
        return f"in {max(minutes, 1)} min"
    if start.date() == now.date():
        return f"today at {start:%H:%M}"
    if start.date() == (now + timedelta(days=1)).date():
        return f"tomorrow at {start:%H:%M}"
    return f"{start:%a %d %b} at {start:%H:%M}"


def _level(start: datetime, now: datetime) -> str:
    minutes = (start - now).total_seconds() / 60
    if minutes <= 60:
        return "now"
    return "today" if start.date() == now.date() else "soon"


def _appt_items(appts: List[dict], now: datetime, who: str, hours: int = 48) -> List[dict]:
    items = []
    for a in appts:
        if (a.get("status") or "scheduled").lower() in INACTIVE:
            continue
        start = appointment_start(a)
        if not start or start < now - timedelta(hours=1) or start > now + timedelta(hours=hours):
            continue
        name = (a.get("patient_name") or a.get("patient_username") or "Patient")
        title = f"{a.get('appointment_type') or 'Appointment'}" + (f" with {name}" if who == "staff" else "")
        items.append({
            "id": f"appt-{a.get('id')}", "kind": "appointment", "level": _level(start, now),
            "title": title, "detail": _when(start, now), "at": start.isoformat(),
        })
    return items


def build_reminders(role: str, username: str, appts: List[dict], goals: List[dict],
                    checkins: List[dict], meds: List[dict], now: Optional[datetime] = None) -> List[dict]:
    """Reminders for one signed-in user, most urgent first."""
    now = now or now_local()
    today = now.date().isoformat()
    if role != "patient":
        items = _appt_items(appts, now, "staff", hours=24)
        todays = [i for i in items if i["at"][:10] == today]
        if len(todays) > 1:
            items.insert(0, {"id": f"day-{today}", "kind": "daily", "level": "today",
                             "title": f"{len(todays)} appointments today", "detail": "Check your schedule", "at": ""})
        return _sorted(items)

    mine = [a for a in appts if username in (a.get("patient_username"), a.get("patient_name"))]
    items = _appt_items(mine, now, "patient")
    for g in goals:
        if (g.get("status") or "pending") == "completed":
            continue
        due = (g.get("due_date") or "")[:10]
        if due and due < today:
            level, detail = "now", f"overdue since {due}"
        elif due == today:
            level, detail = "today", "due today"
        elif not due:
            level, detail = "soon", "assigned by your therapist"
        else:
            continue
        items.append({"id": f"goal-{g.get('id')}", "kind": "homework", "level": level,
                      "title": g.get("title") or "Therapy homework", "detail": detail, "at": ""})
    if not any(_local_day(c.get("created_at")) == today for c in checkins):
        items.append({"id": f"checkin-{today}", "kind": "checkin", "level": "today",
                      "title": "Daily check-in", "detail": "Share your mood, sleep and stress for today", "at": ""})
    active = [m for m in meds if (m.get("status") or "active").lower() not in ("stopped", "completed", "discontinued")]
    if active:
        names = ", ".join(sorted({m.get("medication_name") or "medication" for m in active})[:4])
        items.append({"id": f"meds-{today}", "kind": "medication", "level": "today",
                      "title": "Today's medications", "detail": names, "at": ""})
    return _sorted(items)


def _local_day(iso: Optional[str]) -> str:
    """Local calendar day of a UTC timestamp saved without a zone."""
    try:
        dt = datetime.fromisoformat((iso or "").replace("Z", ""))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(local_tz()).date().isoformat()
    except ValueError:
        return ""


_ORDER = {"now": 0, "today": 1, "soon": 2}


def _sorted(items: List[dict]) -> List[dict]:
    return sorted(items, key=lambda i: (i["kind"] != "daily", _ORDER.get(i["level"], 3), i.get("at") or "~"))


# ----------------------------------------------------------------- e-mail reminders
def _claim(mongo, key: str) -> bool:
    """Record that ``key`` was sent; False if it already was (so a reminder is never repeated)."""
    from pymongo.errors import DuplicateKeyError
    try:
        mongo.reminder_log.insert_one({"_id": key, "sent_at": datetime.utcnow().isoformat()})
        return True
    except DuplicateKeyError:
        return False


def send_due_emails(db) -> int:
    """One pass: appointment notes for the next 24 hours, then the morning digest. Returns mails sent."""
    mongo = db.get_db()
    if mongo is None or not mailer.smtp_configured():
        return 0
    now, sent = now_local(), 0
    patients = {u["username"]: u for u in mongo.users.find({"role": "patient"}, {"_id": 0, "username": 1, "name": 1, "email": 1})}

    for a in db.db_list_appointments():
        start = appointment_start(a)
        if not start or (a.get("status") or "scheduled").lower() in INACTIVE:
            continue
        if not now <= start <= now + timedelta(hours=24):
            continue
        user = patients.get(a.get("patient_username") or "")
        email = (user or {}).get("email") or ""
        if "@" not in email or not _claim(mongo, f"appt:{a.get('id')}"):
            continue
        try:
            mailer.send_mail(email, f"Reminder: your appointment {_when(start, now)}",
                f"Hello {user.get('name') or ''},\n\nThis is a reminder of your {a.get('appointment_type') or 'appointment'} "
                f"on {start:%A %d %B} at {start:%H:%M}.\n\nIf you cannot attend, please contact the clinic.\n")
            sent += 1
        except Exception as exc:
            mongo.reminder_log.delete_one({"_id": f"appt:{a.get('id')}"})  # try again next pass
            log.warning("Appointment reminder not sent (%s)", type(exc).__name__)

    if now.hour >= DIGEST_HOUR:
        today = now.date().isoformat()
        for username, user in patients.items():
            email = user.get("email") or ""
            if "@" not in email:
                continue
            items = [i for i in build_reminders("patient", username, db.db_list_appointments(patient_username=username),
                     db.get_patient_goals(username), db.get_patient_checkins(username),
                     db.get_patient_medications(username), now) if i["kind"] != "daily"]
            if not items or not _claim(mongo, f"digest:{username}:{today}"):
                continue
            lines = "\n".join(f"- {i['title']} ({i['detail']})" for i in items)
            try:
                mailer.send_mail(email, "Your plan for today", f"Hello {user.get('name') or ''},\n\nToday:\n{lines}\n")
                sent += 1
            except Exception as exc:
                mongo.reminder_log.delete_one({"_id": f"digest:{username}:{today}"})
                log.warning("Daily digest not sent (%s)", type(exc).__name__)
    return sent


def start_email_loop(db) -> None:
    """Background thread; does nothing unless SMTP is set and REMINDER_EMAILS is not false."""
    if os.getenv("REMINDER_EMAILS", "true").lower() in ("false", "0", "no", "off") or not mailer.smtp_configured():
        log.info("Reminder e-mails off (SMTP not configured or REMINDER_EMAILS=false)")
        return

    def run():
        while True:
            try:
                n = send_due_emails(db)
                if n:
                    log.info("Sent %d reminder e-mail(s)", n)
            except Exception:
                log.exception("Reminder pass failed")
            time.sleep(LOOP_SECONDS)

    threading.Thread(target=run, name="reminder-emails", daemon=True).start()
