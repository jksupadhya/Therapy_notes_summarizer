import { useState, useEffect, type FormEvent } from "react";
import { useAuth } from "../../auth";
import { api, type Appointment } from "../../api";
import Header from "../../components/Header";

const STANDARD_SLOTS = [
  { time: "09:00", label: "09:00 AM" },
  { time: "10:00", label: "10:00 AM" },
  { time: "11:00", label: "11:00 AM" },
  { time: "12:00", label: "12:00 PM" },
  { time: "14:00", label: "02:00 PM" },
  { time: "14:30", label: "02:30 PM" },
  { time: "15:00", label: "03:00 PM" },
  { time: "16:00", label: "04:00 PM" },
  { time: "17:00", label: "05:00 PM" },
];

function formatTime(t: string) {
  if (!t) return "";
  const [h, min] = t.split(":").map(Number);
  const ampm = h >= 12 ? "PM" : "AM";
  const h12 = h % 12 || 12;
  return `${h12}:${String(min || 0).padStart(2, "0")} ${ampm}`;
}

export default function PatientAppointments() {
  const { username, name } = useAuth();
  const [appointments, setAppointments] = useState<Appointment[]>([]);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [showModal, setShowModal] = useState(false);
  const [message, setMessage] = useState<{ type: "info" | "error" | "warn"; text: string } | null>(null);

  const [date, setDate] = useState("");
  const [time, setTime] = useState("10:00");
  const [type, setType] = useState("Individual CBT Therapy");
  const [notes, setNotes] = useState("");

  // Booked Slots state for selected date
  const [bookedSlots, setBookedSlots] = useState<string[]>([]);
  const [loadingSlots, setLoadingSlots] = useState(false);

  const loadAppointments = async () => {
    try {
      setLoading(true);
      const res = await api.getPatientAppointments(username);
      setAppointments(res.appointments || []);
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAppointments();
  }, [username]);

  // Load booked slots whenever preferred date changes
  useEffect(() => {
    if (!date) {
      setBookedSlots([]);
      return;
    }
    let isCurrent = true;
    setLoadingSlots(true);

    api.getBookedSlots(date)
      .then((res) => {
        if (isCurrent) {
          const booked = (res.booked_slots || []).map((t) => t.slice(0, 5));
          setBookedSlots(booked);

          // If current time is booked, pick the first available standard slot
          if (booked.includes(time.slice(0, 5))) {
            const firstAvailable = STANDARD_SLOTS.find((s) => !booked.includes(s.time));
            if (firstAvailable) {
              setTime(firstAvailable.time);
            }
          }
        }
      })
      .catch((err) => {
        console.error("Failed to load booked slots:", err);
      })
      .finally(() => {
        if (isCurrent) setLoadingSlots(false);
      });

    return () => {
      isCurrent = false;
    };
  }, [date]);

  const isSlotBooked = (testTime: string) => {
    const formatted = testTime.slice(0, 5);
    return bookedSlots.some((b) => b.slice(0, 5) === formatted);
  };

  const handleBook = async (e: FormEvent) => {
    e.preventDefault();
    if (!date) {
      setMessage({ type: "warn", text: "Please choose an appointment date." });
      return;
    }

    if (isSlotBooked(time)) {
      setMessage({
        type: "error",
        text: `The time slot at ${formatTime(time)} on ${date} is already booked by another patient. Please choose an available time.`,
      });
      return;
    }

    try {
      setSubmitting(true);
      setMessage(null);
      await api.patientRequestAppointment({
        patient_name: name || username,
        patient_username: username,
        appointment_date: date,
        appointment_time: time,
        appointment_type: type,
        notes: notes || "Requested by patient via portal",
      });

      setMessage({ type: "info", text: `Appointment successfully booked for ${date} at ${formatTime(time)}!` });
      setShowModal(false);
      setDate("");
      setNotes("");
      await loadAppointments();
    } catch (err: unknown) {
      console.error(err);
      const errMsg = err instanceof Error ? err.message : "Failed to book appointment.";
      if (errMsg.includes("already booked") || errMsg.includes("409")) {
        setMessage({
          type: "error",
          text: `⚠️ This time slot (${formatTime(time)}) was just booked by another patient. Please pick an alternative available slot.`,
        });
        // Refresh booked slots
        if (date) {
          api.getBookedSlots(date).then((res) => {
            setBookedSlots((res.booked_slots || []).map((t) => t.slice(0, 5)));
          });
        }
      } else {
        setMessage({ type: "error", text: errMsg });
      }
    } finally {
      setSubmitting(false);
    }
  };

  const isCurrentTimeBooked = isSlotBooked(time);

  return (
    <>
      <Header
        title="My Appointments"
        subtitle="Manage and schedule your therapy sessions with your care provider."
      />

      {message && (
        <div
          className={`alert ${message.type === "error" ? "alert-error" : message.type === "warn" ? "alert-warn" : "alert-info"}`}
          style={{ marginBottom: "1rem" }}
        >
          {message.text}
        </div>
      )}

      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1rem" }}>
        <div className="eyebrow" style={{ margin: 0 }}>Upcoming & Past Sessions</div>
        <button className="btn btn-primary" onClick={() => setShowModal(true)}>
          + Schedule New Session
        </button>
      </div>

      {showModal && (
        <div className="card" style={{ marginBottom: "1.5rem", border: "2px solid var(--primary)", boxShadow: "var(--shadow-md)" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1rem" }}>
            <h4 style={{ margin: 0, display: "flex", alignItems: "center", gap: "0.5rem" }}>
              🗓️ Book a Therapy Session
            </h4>
            <button className="btn btn-secondary btn-sm" onClick={() => setShowModal(false)}>✕ Close</button>
          </div>

          <form onSubmit={handleBook}>
            <div className="grid grid-2">
              <div className="field">
                <label htmlFor="appt-date" style={{ fontWeight: 600 }}>Preferred Date</label>
                <input
                  id="appt-date"
                  type="date"
                  value={date}
                  min={new Date().toISOString().split("T")[0]}
                  onChange={(e) => setDate(e.target.value)}
                  required
                />
              </div>

              <div className="field">
                <label htmlFor="appt-time" style={{ fontWeight: 600 }}>
                  Preferred Time {loadingSlots && <span style={{ fontSize: "0.75rem", color: "var(--muted)" }}>(Checking availability...)</span>}
                </label>
                <input
                  id="appt-time"
                  type="time"
                  value={time}
                  onChange={(e) => setTime(e.target.value)}
                  required
                  style={{
                    borderColor: isCurrentTimeBooked ? "var(--error)" : undefined,
                  }}
                />
              </div>
            </div>

            {/* Time Slot Availability Grid */}
            {date ? (
              <div style={{ marginBottom: "1.25rem", padding: "0.75rem 1rem", background: "var(--bg-alt)", borderRadius: "8px", border: "1px solid var(--border)" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.5rem" }}>
                  <span style={{ fontSize: "0.85rem", fontWeight: 600, color: "var(--text)" }}>
                    Time Slot Availability for {date}:
                  </span>
                  <div style={{ display: "flex", gap: "0.75rem", fontSize: "0.75rem" }}>
                    <span style={{ display: "flex", alignItems: "center", gap: "0.25rem", color: "var(--accent-dark, #059669)" }}>
                      <span style={{ width: 8, height: 8, borderRadius: "50%", background: "#10b981", display: "inline-block" }} /> Available
                    </span>
                    <span style={{ display: "flex", alignItems: "center", gap: "0.25rem", color: "var(--error)" }}>
                      <span style={{ width: 8, height: 8, borderRadius: "50%", background: "#ef4444", display: "inline-block" }} /> 🔒 Blocked (Booked)
                    </span>
                  </div>
                </div>

                <div style={{ display: "flex", flexWrap: "wrap", gap: "0.45rem" }}>
                  {STANDARD_SLOTS.map((s) => {
                    const booked = isSlotBooked(s.time);
                    const selected = time.slice(0, 5) === s.time;
                    return (
                      <button
                        key={s.time}
                        type="button"
                        disabled={booked}
                        onClick={() => setTime(s.time)}
                        style={{
                          padding: "0.4rem 0.75rem",
                          borderRadius: "6px",
                          fontSize: "0.82rem",
                          fontWeight: selected ? 700 : 500,
                          cursor: booked ? "not-allowed" : "pointer",
                          background: booked
                            ? "rgba(239, 68, 68, 0.08)"
                            : selected
                            ? "var(--primary)"
                            : "var(--bg)",
                          color: booked
                            ? "#ef4444"
                            : selected
                            ? "#ffffff"
                            : "var(--text)",
                          border: booked
                            ? "1px dashed rgba(239, 68, 68, 0.4)"
                            : selected
                            ? "1px solid var(--primary)"
                            : "1px solid var(--border)",
                          textDecoration: booked ? "line-through" : "none",
                          opacity: booked ? 0.7 : 1,
                          display: "flex",
                          alignItems: "center",
                          gap: "0.3rem",
                        }}
                        title={booked ? "Slot already booked by another patient" : "Click to select available slot"}
                      >
                        {booked ? `🔒 ${s.label} (Blocked)` : (selected ? `✓ ${s.label}` : s.label)}
                      </button>
                    );
                  })}
                </div>

                {isCurrentTimeBooked && (
                  <div
                    style={{
                      marginTop: "0.75rem",
                      padding: "0.5rem 0.75rem",
                      borderRadius: "6px",
                      background: "rgba(239, 68, 68, 0.1)",
                      border: "1px solid rgba(239, 68, 68, 0.3)",
                      color: "var(--error)",
                      fontSize: "0.85rem",
                      display: "flex",
                      alignItems: "center",
                      gap: "0.4rem",
                    }}
                  >
                    <span>⛔</span>
                    <span>
                      <strong>Slot Unavailable:</strong> The {formatTime(time)} slot is already booked for this date. Please pick a slot marked in green above.
                    </span>
                  </div>
                )}
              </div>
            ) : (
              <p className="muted" style={{ fontSize: "0.82rem", marginTop: "-0.5rem", marginBottom: "1rem" }}>
                Select a date above to view available and booked time slots.
              </p>
            )}

            <div className="field">
              <label htmlFor="appt-type" style={{ fontWeight: 600 }}>Session Focus</label>
              <select
                id="appt-type"
                value={type}
                onChange={(e) => setType(e.target.value)}
              >
                <option value="Individual CBT Therapy">Individual CBT Therapy (50 min)</option>
                <option value="Anxiety & Stress Check-in">Anxiety & Stress Check-in (30 min)</option>
                <option value="Bi-weekly Progress Review">Bi-weekly Progress Review (50 min)</option>
                <option value="Emergency Consult">Urgent Check-in (30 min)</option>
              </select>
            </div>

            <div className="field">
              <label htmlFor="appt-notes" style={{ fontWeight: 600 }}>Anything specific you would like to discuss?</label>
              <textarea
                id="appt-notes"
                style={{ minHeight: "80px" }}
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="e.g. Discuss new coping strategies for work stress..."
              />
            </div>

            <div style={{ display: "flex", gap: "0.75rem", justifyContent: "flex-end" }}>
              <button type="button" className="btn btn-secondary" onClick={() => setShowModal(false)}>
                Cancel
              </button>
              <button
                type="submit"
                className="btn btn-primary"
                disabled={submitting || isCurrentTimeBooked || !date}
                title={isCurrentTimeBooked ? "Cannot book an already occupied slot" : "Confirm booking"}
              >
                {submitting ? "Booking..." : isCurrentTimeBooked ? "Slot Already Booked" : "Confirm Booking"}
              </button>
            </div>
          </form>
        </div>
      )}

      {loading ? (
        <div className="card muted">Loading appointments...</div>
      ) : appointments.length === 0 ? (
        <div className="card text-center" style={{ padding: "2rem" }}>
          <p className="muted">No appointments found. Click above to book your first session.</p>
        </div>
      ) : (
        <div className="card" style={{ padding: 0, overflow: "hidden" }}>
          <table style={{ width: "100%", borderCollapse: "collapse", textAlign: "left" }}>
            <thead>
              <tr style={{ borderBottom: "1px solid var(--border)", background: "var(--bg-alt)" }}>
                <th style={{ padding: "0.85rem 1rem", fontSize: "0.85rem" }}>Date & Time</th>
                <th style={{ padding: "0.85rem 1rem", fontSize: "0.85rem" }}>Session Type</th>
                <th style={{ padding: "0.85rem 1rem", fontSize: "0.85rem" }}>Notes / Focus</th>
                <th style={{ padding: "0.85rem 1rem", fontSize: "0.85rem" }}>Status</th>
              </tr>
            </thead>
            <tbody>
              {appointments.map((a) => (
                <tr key={a.id} style={{ borderBottom: "1px solid var(--border)" }}>
                  <td style={{ padding: "0.85rem 1rem", fontWeight: 600 }}>
                    {a.appointment_date} <span className="muted" style={{ fontWeight: 400 }}>at {formatTime(a.appointment_time)}</span>
                  </td>
                  <td style={{ padding: "0.85rem 1rem" }}>{a.appointment_type}</td>
                  <td style={{ padding: "0.85rem 1rem", color: "var(--muted)", fontSize: "0.9rem" }}>{a.notes || "—"}</td>
                  <td style={{ padding: "0.85rem 1rem" }}>
                    <span className={`pill ${a.status === "completed" ? "pill-ok" : a.status === "cancelled" ? "pill-error" : "pill-wait"}`}>
                      {a.status === "completed" ? "✓ Completed" : a.status === "cancelled" ? "✕ Cancelled" : "Scheduled"}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
