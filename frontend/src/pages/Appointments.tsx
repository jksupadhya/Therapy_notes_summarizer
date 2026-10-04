import { useEffect, useState } from "react";
import { api, Appointment, AppointmentCreate, AppointmentUpdate } from "../api";
import Header from "../components/Header";

const TYPES = [
  "Initial Consultation",
  "Therapy Session",
  "Follow-up",
  "Assessment",
  "Intake Interview",
  "Group Therapy",
  "Medication Review",
  "Crisis Intervention",
];

const STATUSES: Appointment["status"][] = ["scheduled", "completed", "cancelled", "no-show"];

const STATUS_LABELS: Record<Appointment["status"], string> = {
  scheduled: "Scheduled",
  completed: "Completed",
  cancelled: "Cancelled",
  "no-show": "No-show",
};

const STATUS_COLORS: Record<Appointment["status"], string> = {
  scheduled: "#0891b2",
  completed: "#059669",
  cancelled: "#b91c1c",
  "no-show": "#92400e",
};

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

function todayStr() {
  return new Date().toISOString().split("T")[0];
}

interface FormState {
  patient_name: string;
  appointment_date: string;
  appointment_time: string;
  appointment_type: string;
  notes: string;
  status: string;
}

const EMPTY_FORM: FormState = {
  patient_name: "",
  appointment_date: todayStr(),
  appointment_time: "09:00",
  appointment_type: TYPES[1],
  notes: "",
  status: "scheduled",
};

function formatDate(d: string) {
  if (!d) return "";
  const [y, m, day] = d.split("-");
  return `${day}/${m}/${y}`;
}

function formatTime(t: string) {
  if (!t) return "";
  const [h, min] = t.split(":").map(Number);
  const ampm = h >= 12 ? "PM" : "AM";
  const h12 = h % 12 || 12;
  return `${h12}:${String(min).padStart(2, "0")} ${ampm}`;
}

export default function Appointments() {
  const [appointments, setAppointments] = useState<Appointment[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  // modal state
  const [showModal, setShowModal] = useState(false);
  const [editId, setEditId] = useState<string | null>(null);
  const [form, setForm] = useState<FormState>(EMPTY_FORM);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState("");
  const [bookedSlots, setBookedSlots] = useState<string[]>([]);

  // filter
  const [filterStatus, setFilterStatus] = useState<string>("all");
  const [filterDate, setFilterDate] = useState<string>("");

  // delete confirmation
  const [deleteId, setDeleteId] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);

  async function load() {
    setLoading(true);
    setError("");
    try {
      const { appointments: list } = await api.listAppointments();
      setAppointments(list);
    } catch (e) {
      setError((e instanceof Error ? e.message : "Failed to load") + ". Is the backend running?");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { load(); }, []);

  useEffect(() => {
    if (!form.appointment_date || !showModal) {
      setBookedSlots([]);
      return;
    }
    api.getBookedSlots(form.appointment_date)
      .then((res) => {
        const curAppt = editId ? appointments.find((a) => a.id === editId) : null;
        const curTime = curAppt ? curAppt.appointment_time.slice(0, 5) : null;
        const filtered = (res.booked_slots || [])
          .map((t) => t.slice(0, 5))
          .filter((t) => !(editId && t === curTime));
        setBookedSlots(filtered);
      })
      .catch((err) => console.error(err));
  }, [form.appointment_date, showModal, editId]);

  function openCreate() {
    setEditId(null);
    setForm({ ...EMPTY_FORM, appointment_date: todayStr() });
    setFormError("");
    setShowModal(true);
  }

  function openEdit(a: Appointment) {
    setEditId(a.id);
    setForm({
      patient_name: a.patient_name,
      appointment_date: a.appointment_date,
      appointment_time: a.appointment_time,
      appointment_type: a.appointment_type,
      notes: a.notes,
      status: a.status,
    });
    setFormError("");
    setShowModal(true);
  }

  async function handleSave() {
    if (!form.patient_name.trim()) { setFormError("Patient name is required."); return; }
    if (!form.appointment_date) { setFormError("Date is required."); return; }
    if (!form.appointment_time) { setFormError("Time is required."); return; }

    const isBooked = form.status !== "cancelled" && bookedSlots.includes(form.appointment_time.slice(0, 5));
    if (isBooked) {
      setFormError(`The time slot at ${formatTime(form.appointment_time)} on ${form.appointment_date} is already booked by another patient.`);
      return;
    }

    setSaving(true);
    setFormError("");
    try {
      if (editId) {
        const updated = await api.updateAppointment(editId, form as AppointmentUpdate);
        setAppointments((prev) => prev.map((a) => (a.id === editId ? updated : a)));
      } else {
        const created = await api.createAppointment(form as AppointmentCreate);
        setAppointments((prev) =>
          [...prev, created].sort((a, b) =>
            a.appointment_date.localeCompare(b.appointment_date) ||
            a.appointment_time.localeCompare(b.appointment_time)
          )
        );
      }
      setShowModal(false);
    } catch (e) {
      setFormError(e instanceof Error ? e.message : "Save failed.");
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete() {
    if (!deleteId) return;
    setDeleting(true);
    try {
      await api.deleteAppointment(deleteId);
      setAppointments((prev) => prev.filter((a) => a.id !== deleteId));
      setDeleteId(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Delete failed.");
    } finally {
      setDeleting(false);
    }
  }

  const filtered = appointments.filter((a) => {
    if (filterStatus !== "all" && a.status !== filterStatus) return false;
    if (filterDate && a.appointment_date !== filterDate) return false;
    return true;
  });

  const counts = {
    all: appointments.length,
    scheduled: appointments.filter((a) => a.status === "scheduled").length,
    completed: appointments.filter((a) => a.status === "completed").length,
    cancelled: appointments.filter((a) => a.status === "cancelled").length,
    "no-show": appointments.filter((a) => a.status === "no-show").length,
  };

  const today = todayStr();
  const todayCount = appointments.filter((a) => a.appointment_date === today && a.status === "scheduled").length;
  const upcomingCount = appointments.filter((a) => a.appointment_date > today && a.status === "scheduled").length;

  return (
    <>
      <Header title="Appointments" subtitle="Schedule and manage patient appointments." />

      {/* Summary metrics */}
      <div className="grid grid-4" style={{ marginBottom: "1.25rem" }}>
        <div className="metric">
          <div className="label">Total</div>
          <div className="value">{appointments.length}</div>
        </div>
        <div className="metric">
          <div className="label">Today</div>
          <div className="value" style={{ color: todayCount > 0 ? "var(--accent)" : undefined }}>{todayCount}</div>
        </div>
        <div className="metric">
          <div className="label">Upcoming</div>
          <div className="value">{upcomingCount}</div>
        </div>
        <div className="metric">
          <div className="label">Completed</div>
          <div className="value">{counts.completed}</div>
        </div>
      </div>

      {/* Toolbar */}
      <div className="card" style={{ marginBottom: "1rem", padding: "0.9rem 1.25rem" }}>
        <div className="row" style={{ justifyContent: "space-between", flexWrap: "wrap", gap: "0.75rem" }}>
          <div className="row" style={{ gap: "0.5rem", flexWrap: "wrap" }}>
            {/* Status filter */}
            <div className="segmented">
              {(["all", ...STATUSES] as const).map((s) => (
                <button
                  key={s}
                  className={filterStatus === s ? "active" : ""}
                  onClick={() => setFilterStatus(s)}
                >
                  {s === "all" ? `All (${counts.all})` : `${STATUS_LABELS[s as Appointment["status"]]} (${counts[s as Appointment["status"]]})`}
                </button>
              ))}
            </div>
            {/* Date filter */}
            <input
              type="date"
              value={filterDate}
              onChange={(e) => setFilterDate(e.target.value)}
              style={{
                padding: "0.4rem 0.7rem",
                border: "1px solid var(--border)",
                borderRadius: "8px",
                fontSize: "0.9rem",
                color: "var(--text)",
                background: "var(--surface)",
              }}
              title="Filter by date"
            />
            {filterDate && (
              <button className="btn btn-secondary" style={{ padding: "0.4rem 0.7rem" }} onClick={() => setFilterDate("")}>
                ✕ Clear date
              </button>
            )}
          </div>
          <button className="btn btn-primary" onClick={openCreate}>
            + New Appointment
          </button>
        </div>
      </div>

      {error && <div className="alert alert-error" style={{ marginBottom: "1rem" }}>{error}</div>}

      {/* Appointments list */}
      {loading ? (
        <div className="card" style={{ textAlign: "center", padding: "2.5rem" }}>
          <span className="spinner" style={{ borderColor: "rgba(8,145,178,0.3)", borderTopColor: "var(--primary)", width: 28, height: 28 }} />
          <p className="muted" style={{ marginTop: "0.75rem" }}>Loading appointments…</p>
        </div>
      ) : filtered.length === 0 ? (
        <div className="card" style={{ textAlign: "center", padding: "2.5rem" }}>
          <p style={{ fontSize: "2rem", marginBottom: "0.5rem" }}>📅</p>
          <h4>No appointments found</h4>
          <p className="muted" style={{ marginTop: "0.4rem" }}>
            {appointments.length === 0
              ? "Get started by creating your first appointment."
              : "No appointments match the current filters."}
          </p>
          {appointments.length === 0 && (
            <button className="btn btn-primary" style={{ marginTop: "1rem" }} onClick={openCreate}>
              + New Appointment
            </button>
          )}
        </div>
      ) : (
        <div className="stack">
          {filtered.map((a) => (
            <div
              key={a.id}
              className="card"
              style={{
                display: "flex",
                alignItems: "flex-start",
                gap: "1rem",
                padding: "1rem 1.25rem",
                borderLeft: `4px solid ${STATUS_COLORS[a.status]}`,
              }}
            >
              {/* Date/time badge */}
              <div
                style={{
                  minWidth: 68,
                  background: a.appointment_date === today ? "var(--primary)" : "#f0f9ff",
                  border: `1px solid ${a.appointment_date === today ? "var(--primary)" : "var(--border)"}`,
                  borderRadius: 10,
                  padding: "0.5rem 0.6rem",
                  textAlign: "center",
                  flexShrink: 0,
                }}
              >
                <div
                  style={{
                    fontSize: "0.72rem",
                    fontWeight: 700,
                    textTransform: "uppercase",
                    color: a.appointment_date === today ? "#e0f7ff" : "var(--muted)",
                    letterSpacing: "0.06em",
                  }}
                >
                  {a.appointment_date === today
                    ? "TODAY"
                    : new Date(a.appointment_date + "T12:00:00").toLocaleString("en-US", { month: "short" }).toUpperCase()}
                </div>
                <div
                  style={{
                    fontSize: "1.5rem",
                    fontWeight: 800,
                    lineHeight: 1.1,
                    color: a.appointment_date === today ? "#fff" : "var(--primary-dark)",
                  }}
                >
                  {a.appointment_date === today
                    ? new Date(a.appointment_date + "T12:00:00").getDate()
                    : new Date(a.appointment_date + "T12:00:00").getDate()}
                </div>
                <div style={{ fontSize: "0.75rem", color: a.appointment_date === today ? "#b2eeff" : "var(--muted)", marginTop: 2 }}>
                  {formatTime(a.appointment_time)}
                </div>
              </div>

              {/* Details */}
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ display: "flex", alignItems: "center", gap: "0.6rem", flexWrap: "wrap" }}>
                  <span style={{ fontWeight: 700, fontSize: "1rem" }}>{a.patient_name}</span>
                  <span
                    className="pill"
                    style={{
                      background: STATUS_COLORS[a.status] + "22",
                      color: STATUS_COLORS[a.status],
                      border: `1px solid ${STATUS_COLORS[a.status]}44`,
                      fontSize: "0.78rem",
                      padding: "0.15rem 0.55rem",
                      borderRadius: 20,
                      fontWeight: 600,
                    }}
                  >
                    {STATUS_LABELS[a.status]}
                  </span>
                </div>
                <div className="muted" style={{ fontSize: "0.88rem", marginTop: "0.2rem" }}>
                  {a.appointment_type} &middot; {formatDate(a.appointment_date)} at {formatTime(a.appointment_time)}
                </div>
                {a.notes && (
                  <div
                    style={{
                      marginTop: "0.4rem",
                      fontSize: "0.88rem",
                      color: "var(--muted)",
                      background: "#f7fbfc",
                      border: "1px solid var(--border)",
                      borderRadius: 8,
                      padding: "0.4rem 0.6rem",
                    }}
                  >
                    {a.notes}
                  </div>
                )}
              </div>

              {/* Actions */}
              <div className="row" style={{ flexShrink: 0, gap: "0.4rem" }}>
                {/* Quick status change */}
                {a.status === "scheduled" && (
                  <>
                    <button
                      className="btn btn-secondary"
                      style={{ padding: "0.35rem 0.7rem", fontSize: "0.82rem" }}
                      title="Mark completed"
                      onClick={() => {
                        api.updateAppointment(a.id, { status: "completed" }).then((updated) =>
                          setAppointments((prev) => prev.map((x) => (x.id === a.id ? updated : x)))
                        );
                      }}
                    >
                      ✓ Done
                    </button>
                    <button
                      className="btn btn-secondary"
                      style={{ padding: "0.35rem 0.7rem", fontSize: "0.82rem" }}
                      title="Mark no-show"
                      onClick={() => {
                        api.updateAppointment(a.id, { status: "no-show" }).then((updated) =>
                          setAppointments((prev) => prev.map((x) => (x.id === a.id ? updated : x)))
                        );
                      }}
                    >
                      ✗ No-show
                    </button>
                  </>
                )}
                <button
                  className="btn btn-secondary"
                  style={{ padding: "0.35rem 0.7rem", fontSize: "0.82rem" }}
                  onClick={() => openEdit(a)}
                >
                  ✎ Edit
                </button>
                <button
                  className="icon-btn"
                  style={{ padding: "0.35rem 0.5rem", color: "var(--danger)" }}
                  title="Delete appointment"
                  onClick={() => setDeleteId(a.id)}
                >
                  🗑
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Create / Edit Modal */}
      {showModal && (
        <div
          style={{
            position: "fixed",
            inset: 0,
            background: "rgba(14,42,56,0.45)",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            zIndex: 1000,
            padding: "1rem",
          }}
          onClick={(e) => e.target === e.currentTarget && setShowModal(false)}
        >
          <div
            className="card"
            style={{
              width: "100%",
              maxWidth: 520,
              maxHeight: "90vh",
              overflowY: "auto",
              boxShadow: "var(--shadow-lg)",
              borderTop: "4px solid var(--primary)",
            }}
          >
            <h3 style={{ marginBottom: "1.25rem" }}>
              {editId ? "Edit Appointment" : "New Appointment"}
            </h3>

            <div className="field">
              <label htmlFor="apt-patient">Patient name *</label>
              <input
                id="apt-patient"
                type="text"
                value={form.patient_name}
                placeholder="Full name"
                onChange={(e) => setForm((f) => ({ ...f, patient_name: e.target.value }))}
              />
            </div>

            <div className="grid grid-2" style={{ marginTop: "0.75rem" }}>
              <div className="field">
                <label htmlFor="apt-date">Date *</label>
                <input
                  id="apt-date"
                  type="date"
                  value={form.appointment_date}
                  onChange={(e) => setForm((f) => ({ ...f, appointment_date: e.target.value }))}
                />
              </div>
              <div className="field">
                <label htmlFor="apt-time">Time *</label>
                <input
                  id="apt-time"
                  type="time"
                  value={form.appointment_time}
                  onChange={(e) => setForm((f) => ({ ...f, appointment_time: e.target.value }))}
                  style={{
                    borderColor: form.status !== "cancelled" && bookedSlots.includes(form.appointment_time.slice(0, 5)) ? "var(--danger, #dc2626)" : undefined,
                  }}
                />
              </div>
            </div>

            {/* Time Slot Availability Grid */}
            {form.appointment_date && (
              <div style={{ marginTop: "0.75rem", padding: "0.65rem 0.85rem", background: "var(--bg-alt)", borderRadius: "8px", border: "1px solid var(--border)" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.4rem" }}>
                  <span style={{ fontSize: "0.8rem", fontWeight: 600, color: "var(--text)" }}>
                    Time Slot Availability:
                  </span>
                  <div style={{ display: "flex", gap: "0.6rem", fontSize: "0.72rem" }}>
                    <span style={{ display: "flex", alignItems: "center", gap: "0.2rem", color: "var(--accent-dark, #059669)" }}>
                      <span style={{ width: 7, height: 7, borderRadius: "50%", background: "#10b981", display: "inline-block" }} /> Available
                    </span>
                    <span style={{ display: "flex", alignItems: "center", gap: "0.2rem", color: "var(--error, #ef4444)" }}>
                      <span style={{ width: 7, height: 7, borderRadius: "50%", background: "#ef4444", display: "inline-block" }} /> 🔒 Booked
                    </span>
                  </div>
                </div>

                <div style={{ display: "flex", flexWrap: "wrap", gap: "0.35rem" }}>
                  {STANDARD_SLOTS.map((s) => {
                    const booked = form.status !== "cancelled" && bookedSlots.includes(s.time);
                    const selected = form.appointment_time.slice(0, 5) === s.time;
                    return (
                      <button
                        key={s.time}
                        type="button"
                        disabled={booked}
                        onClick={() => setForm((f) => ({ ...f, appointment_time: s.time }))}
                        style={{
                          padding: "0.35rem 0.65rem",
                          borderRadius: "6px",
                          fontSize: "0.78rem",
                          fontWeight: selected ? 700 : 500,
                          cursor: booked ? "not-allowed" : "pointer",
                          border: selected
                            ? "2px solid var(--primary, #0284c7)"
                            : "1px solid var(--border)",
                          background: booked
                            ? "#fee2e2"
                            : selected
                            ? "var(--primary-bg, #e0f2fe)"
                            : "var(--surface)",
                          color: booked
                            ? "#991b1b"
                            : selected
                            ? "var(--primary-dark, #0369a1)"
                            : "var(--text)",
                          opacity: booked ? 0.75 : 1,
                          textDecoration: booked ? "line-through" : "none",
                          transition: "all 0.15s ease",
                        }}
                      >
                        {s.label} {booked ? "🔒" : ""}
                      </button>
                    );
                  })}
                </div>

                {form.status !== "cancelled" && bookedSlots.includes(form.appointment_time.slice(0, 5)) && (
                  <div style={{ marginTop: "0.5rem", fontSize: "0.78rem", color: "#dc2626", fontWeight: 600 }}>
                    ⚠️ This time slot ({formatTime(form.appointment_time)}) is already booked. Please choose an available time.
                  </div>
                )}
              </div>
            )}

            <div className="field" style={{ marginTop: "0.75rem" }}>
              <label htmlFor="apt-type">Appointment type</label>
              <select
                id="apt-type"
                value={form.appointment_type}
                onChange={(e) => setForm((f) => ({ ...f, appointment_type: e.target.value }))}
                style={{
                  width: "100%",
                  padding: "0.6rem 0.75rem",
                  border: "1px solid var(--border)",
                  borderRadius: 10,
                  fontSize: "0.95rem",
                  background: "var(--surface)",
                  color: "var(--text)",
                  appearance: "auto",
                }}
              >
                {TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
              </select>
            </div>

            {editId && (
              <div className="field" style={{ marginTop: "0.75rem" }}>
                <label htmlFor="apt-status">Status</label>
                <select
                  id="apt-status"
                  value={form.status}
                  onChange={(e) => setForm((f) => ({ ...f, status: e.target.value }))}
                  style={{
                    width: "100%",
                    padding: "0.6rem 0.75rem",
                    border: "1px solid var(--border)",
                    borderRadius: 10,
                    fontSize: "0.95rem",
                    background: "var(--surface)",
                    color: "var(--text)",
                    appearance: "auto",
                  }}
                >
                  {STATUSES.map((s) => <option key={s} value={s}>{STATUS_LABELS[s]}</option>)}
                </select>
              </div>
            )}

            <div className="field" style={{ marginTop: "0.75rem" }}>
              <label htmlFor="apt-notes">Notes</label>
              <textarea
                id="apt-notes"
                value={form.notes}
                placeholder="Optional clinical notes, reminders…"
                rows={3}
                onChange={(e) => setForm((f) => ({ ...f, notes: e.target.value }))}
                style={{
                  width: "100%",
                  padding: "0.6rem 0.75rem",
                  border: "1px solid var(--border)",
                  borderRadius: 10,
                  fontSize: "0.95rem",
                  fontFamily: "inherit",
                  resize: "vertical",
                  background: "var(--surface)",
                  color: "var(--text)",
                }}
              />
            </div>

            {formError && (
              <div className="alert alert-error" style={{ marginTop: "0.75rem" }}>{formError}</div>
            )}

            <div className="row" style={{ marginTop: "1.25rem", justifyContent: "flex-end" }}>
              <button className="btn btn-secondary" onClick={() => setShowModal(false)} disabled={saving}>
                Cancel
              </button>
              <button
                className="btn btn-primary"
                onClick={handleSave}
                disabled={saving || (form.status !== "cancelled" && bookedSlots.includes(form.appointment_time.slice(0, 5)))}
              >
                {saving ? <span className="spinner" /> : editId ? "Save changes" : "Create appointment"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Delete confirmation modal */}
      {deleteId && (
        <div
          style={{
            position: "fixed",
            inset: 0,
            background: "rgba(14,42,56,0.45)",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            zIndex: 1000,
            padding: "1rem",
          }}
          onClick={(e) => e.target === e.currentTarget && setDeleteId(null)}
        >
          <div
            className="card"
            style={{ width: "100%", maxWidth: 380, boxShadow: "var(--shadow-lg)", borderTop: "4px solid var(--danger)" }}
          >
            <h3 style={{ color: "var(--danger)" }}>Delete appointment?</h3>
            <p style={{ marginTop: "0.5rem", color: "var(--muted)" }}>
              This action cannot be undone. The appointment will be permanently removed.
            </p>
            <div className="row" style={{ marginTop: "1.25rem", justifyContent: "flex-end" }}>
              <button className="btn btn-secondary" onClick={() => setDeleteId(null)} disabled={deleting}>
                Cancel
              </button>
              <button
                className="btn btn-primary"
                style={{ background: "var(--danger)", borderColor: "var(--danger)" }}
                onClick={handleDelete}
                disabled={deleting}
              >
                {deleting ? <span className="spinner" /> : "Delete"}
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
