import { useState, useEffect } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../../auth";
import { api, type Appointment, type PatientGoal } from "../../api";
import Header from "../../components/Header";
import Avatar from "../../components/Avatar";

export default function PatientHome() {
  const { username, name, photo } = useAuth();
  const [appointments, setAppointments] = useState<Appointment[]>([]);
  const [goals, setGoals] = useState<PatientGoal[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function loadData() {
      try {
        const [apptsRes, goalsRes] = await Promise.all([
          api.getPatientAppointments(username),
          api.getPatientGoals(username),
        ]);
        setAppointments(apptsRes.appointments || []);
        setGoals(goalsRes.goals || []);
      } catch (e) {
        console.error("Failed to load patient home data", e);
      } finally {
        setLoading(false);
      }
    }
    loadData();
  }, [username]);

  const upcomingAppt = appointments.find((a) => a.status === "scheduled");
  const pendingGoals = goals.filter((g) => g.status === "pending");
  const completedGoals = goals.filter((g) => g.status === "completed");

  const toggleGoal = async (goalId: string) => {
    try {
      const updated = await api.togglePatientGoal(goalId, username);
      setGoals((prev) => prev.map((g) => (g.id === updated.id ? updated : g)));
    } catch (e) {
      console.error(e);
    }
  };

  return (
    <>
      <Link to="/patient/profile" className="avatar-row" style={{ textDecoration: "none", marginBottom: "0.75rem" }}>
        <Avatar name={name || username} photo={photo} size={44} />
        <span className="muted">View or edit my profile</span>
      </Link>
      <Header
        title="My Care Portal"
        subtitle={`Welcome, ${name || username} — your therapy space & wellness companion.`}
      />

      <div className="grid grid-3" style={{ marginBottom: "1.25rem" }}>
        <div className="card" style={{ background: "linear-gradient(135deg, #ecfeff 0%, #ffffff 100%)", borderColor: "#a5f3fc" }}>
          <span className="eyebrow" style={{ color: "#0891b2" }}>Next Therapy Session</span>
          {upcomingAppt ? (
            <div style={{ marginTop: "0.5rem" }}>
              <div style={{ fontSize: "1.25rem", fontWeight: 700, color: "var(--text)" }}>
                {upcomingAppt.appointment_date} at {upcomingAppt.appointment_time}
              </div>
              <div className="muted" style={{ fontSize: "0.9rem", marginTop: "0.25rem" }}>
                {upcomingAppt.appointment_type}
              </div>
              <Link to="/patient/appointments" className="btn btn-secondary btn-sm" style={{ marginTop: "0.75rem" }}>
                View Appointment Details →
              </Link>
            </div>
          ) : (
            <div style={{ marginTop: "0.5rem" }}>
              <div className="muted">No upcoming appointments scheduled.</div>
              <Link to="/patient/appointments" className="btn btn-primary btn-sm" style={{ marginTop: "0.75rem" }}>
                Request Session →
              </Link>
            </div>
          )}
        </div>

        <div className="card">
          <span className="eyebrow">Therapy Action Items</span>
          <div style={{ fontSize: "1.25rem", fontWeight: 700, marginTop: "0.5rem" }}>
            {completedGoals.length} / {goals.length} Completed
          </div>
          <div className="muted" style={{ fontSize: "0.9rem", marginTop: "0.25rem" }}>
            {pendingGoals.length} active practice items assigned
          </div>
          <Link to="/patient/goals" className="btn btn-secondary btn-sm" style={{ marginTop: "0.75rem" }}>
            Open Care Plan →
          </Link>
        </div>

        <div className="card" style={{ background: "linear-gradient(135deg, #f0fdf4 0%, #ffffff 100%)", borderColor: "#bbf7d0" }}>
          <span className="eyebrow" style={{ color: "#059669" }}>Daily Wellness Check-in</span>
          <p style={{ marginTop: "0.5rem", fontSize: "0.95rem" }}>
            Take 60 seconds to log how you feel before your next session.
          </p>
          <Link to="/patient/checkin" className="btn btn-accent btn-sm" style={{ marginTop: "0.75rem" }}>
            Log Today's Mood & Notes →
          </Link>
        </div>
      </div>

      <div className="grid grid-2">
        <div className="card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.75rem" }}>
            <span className="eyebrow">My Therapy Homework</span>
            <Link to="/patient/goals" style={{ fontSize: "0.85rem", fontWeight: 600 }}>View all ({goals.length})</Link>
          </div>
          {loading ? (
            <div className="muted">Loading action items...</div>
          ) : goals.length === 0 ? (
            <p className="muted">No homework items currently assigned by your therapist.</p>
          ) : (
            <div>
              {goals.slice(0, 3).map((goal) => (
                <div key={goal.id} className={`patient-goal-item ${goal.status === "completed" ? "completed" : ""}`}>
                  <input
                    type="checkbox"
                    className="patient-goal-checkbox"
                    checked={goal.status === "completed"}
                    onChange={() => toggleGoal(goal.id)}
                    aria-label={`Mark ${goal.title} complete`}
                  />
                  <div style={{ flex: 1 }}>
                    <div style={{ fontWeight: 600, textDecoration: goal.status === "completed" ? "line-through" : "none" }}>
                      {goal.title}
                    </div>
                    {goal.description && (
                      <div className="muted" style={{ fontSize: "0.85rem", marginTop: "0.15rem" }}>
                        {goal.description}
                      </div>
                    )}
                    <span className="muted" style={{ fontSize: "0.78rem" }}>Due: {goal.due_date || "Ongoing"}</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="card">
          <span className="eyebrow">Grounding & Calming Tools</span>
          <h4>Box Breathing (4-4-4-4)</h4>
          <p style={{ fontSize: "0.95rem", color: "var(--muted)", marginBottom: "0.85rem" }}>
            A proven somatic calming technique to reset your nervous system when feeling anxious or overwhelmed:
          </p>
          <ol style={{ paddingLeft: "1.2rem", margin: "0 0 1rem", fontSize: "0.9rem", color: "var(--text)" }}>
            <li><strong>Inhale</strong> slowly through your nose for 4 seconds.</li>
            <li><strong>Hold</strong> your lungs full for 4 seconds.</li>
            <li><strong>Exhale</strong> smoothly through your mouth for 4 seconds.</li>
            <li><strong>Rest</strong> with lungs empty for 4 seconds, then repeat 3 times.</li>
          </ol>
          <div className="alert alert-info" style={{ margin: 0, fontSize: "0.85rem" }}>
            💡 Need immediate support between sessions? You can reach the 988 Suicide & Crisis Lifeline 24/7 by calling or texting <strong>988</strong>.
          </div>
        </div>
      </div>
    </>
  );
}
