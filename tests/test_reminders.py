"""Reminder rules (pure functions, fixed clock)."""
from datetime import datetime

import pytest

from backend import reminders as r

NOW = datetime(2026, 12, 14, 9, 0, tzinfo=r.local_tz())


def appt(i, date, time, status="scheduled", user="asha"):
    return {"id": i, "patient_username": user, "patient_name": "Asha", "appointment_date": date,
            "appointment_time": time, "appointment_type": "Therapy Session", "status": status}


@pytest.mark.unit
def test_patient_gets_appointment_homework_checkin_and_meds():
    items = r.build_reminders(
        "patient", "asha",
        [appt("a1", "2026-12-14", "09:30"), appt("a2", "2026-12-14", "08:00", status="cancelled"),
         appt("a3", "2026-12-20", "10:00"), appt("a4", "2026-12-14", "10:00", user="other")],
        [{"id": "g1", "title": "Walk", "status": "pending", "due_date": "2026-12-13"},
         {"id": "g2", "title": "Journal", "status": "completed", "due_date": "2026-12-13"}],
        [], [{"medication_name": "Sertraline", "status": "active"}], NOW)
    ids = [i["id"] for i in items]
    assert "appt-a1" in ids and "appt-a2" not in ids and "appt-a3" not in ids and "appt-a4" not in ids
    assert "goal-g1" in ids and "goal-g2" not in ids
    assert any(i["kind"] == "checkin" for i in items) and any(i["kind"] == "medication" for i in items)
    assert items[0]["level"] == "now"  # the overdue homework / imminent appointment come first
    assert next(i for i in items if i["id"] == "appt-a1")["detail"] == "in 30 min"


@pytest.mark.unit
def test_checkin_done_today_is_not_repeated():
    done = [{"created_at": "2026-12-14T01:00:00"}]  # 06:30 local
    items = r.build_reminders("patient", "asha", [], [], done, [], NOW)
    assert not any(i["kind"] == "checkin" for i in items)


@pytest.mark.unit
def test_staff_sees_all_todays_appointments_with_a_summary():
    items = r.build_reminders("therapist", "dr", [appt("a1", "2026-12-14", "10:00"),
                              appt("a2", "2026-12-14", "11:00", user="x")], [], [], [], NOW)
    assert items[0]["kind"] == "daily" and "2 appointments" in items[0]["title"]
    assert sum(i["kind"] == "appointment" for i in items) == 2
