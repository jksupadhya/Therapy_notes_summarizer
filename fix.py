import sys
import re

with open('backend/apis.py', 'r', errors='ignore') as f:
    text = f.read()

# Fix api_get_booked_slots
text = re.sub(
    r"(    def api_get_booked_slots\(date: str\):\n.*?        return \{'date': date, 'booked_slots': booked\})\n        booked = \[\n            a\['appointment_time'\] for a in _appointments\.values\(\)\n            if a\.get\('appointment_date'\) == date and a\.get\('status'\) != 'cancelled'\n        \]\n        return \{'date': date, 'booked_slots': booked\}",
    r"\1",
    text,
    flags=re.DOTALL
)

# Fix api_update_appointment
text = re.sub(
    r"(    def api_update_appointment\(appt_id: str, req: AppointmentUpdate\):\n.*?        except ValueError as ve:\n            raise HTTPException\(status_code=409, detail=str\(ve\)\))\n        except ValueError as ve:\n            raise HTTPException\(status_code=409, detail=str\(ve\)\)\n        if appt_id not in _appointments:\n            raise HTTPException\(status_code=404, detail='Appointment not found'\)\n        appt = _appointments\[appt_id\]\n        appt\.update\(update_data\)\n        appt\['updated_at'\] = datetime\.utcnow\(\)\.isoformat\(\)\n        return appt",
    r"\1",
    text,
    flags=re.DOTALL
)

# Fix api_delete_appointment
text = re.sub(
    r"(    def api_delete_appointment\(appt_id: str\):\n.*?        return \{'deleted': appt_id\})\n        if appt_id not in _appointments:\n            raise HTTPException\(status_code=404, detail='Appointment not found'\)\n        del _appointments\[appt_id\]\n        return \{'deleted': appt_id\}",
    r"\1",
    text,
    flags=re.DOTALL
)

with open('backend/apis.py', 'w', encoding='utf-8') as f:
    f.write(text)
