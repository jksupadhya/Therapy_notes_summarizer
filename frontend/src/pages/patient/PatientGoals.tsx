import { useState, useEffect } from "react";
import { useAuth } from "../../auth";
import { api, type PatientGoal } from "../../api";
import Header from "../../components/Header";

export default function PatientGoals() {
  const { username } = useAuth();
  const [goals, setGoals] = useState<PatientGoal[]>([]);
  const [loading, setLoading] = useState(true);

  const loadGoals = async () => {
    try {
      setLoading(true);
      const res = await api.getPatientGoals(username);
      setGoals(res.goals || []);
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadGoals();
  }, [username]);

  const handleToggle = async (goalId: string) => {
    try {
      const updated = await api.togglePatientGoal(goalId, username);
      setGoals((prev) => prev.map((g) => (g.id === updated.id ? updated : g)));
    } catch (e) {
      console.error(e);
    }
  };

  const pending = goals.filter((g) => g.status === "pending");
  const completed = goals.filter((g) => g.status === "completed");

  return (
    <>
      <Header
        title="Care Plan & Therapy Homework"
        subtitle="Action items, reflection practices, and behavioral experiments agreed upon with your therapist."
      />

      <div className="grid grid-2" style={{ marginBottom: "1.25rem" }}>
        <div className="card">
          <span className="eyebrow">Active Action Items ({pending.length})</span>
          <h4>To-Do This Week</h4>
          {loading ? (
            <div className="muted">Loading goals...</div>
          ) : pending.length === 0 ? (
            <p className="muted" style={{ marginTop: "0.5rem" }}>
              🎉 All active homework completed! Great job following through on your care plan.
            </p>
          ) : (
            <div style={{ marginTop: "0.85rem" }}>
              {pending.map((goal) => (
                <div key={goal.id} className="patient-goal-item">
                  <input
                    type="checkbox"
                    className="patient-goal-checkbox"
                    checked={false}
                    onChange={() => handleToggle(goal.id)}
                    aria-label={`Mark ${goal.title} complete`}
                  />
                  <div style={{ flex: 1 }}>
                    <div style={{ fontWeight: 600 }}>{goal.title}</div>
                    {goal.description && (
                      <div className="muted" style={{ fontSize: "0.88rem", marginTop: "0.2rem" }}>
                        {goal.description}
                      </div>
                    )}
                    <div style={{ fontSize: "0.8rem", color: "var(--primary-dark)", marginTop: "0.3rem" }}>
                      Target: {goal.due_date || "Ongoing practice"}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="card">
          <span className="eyebrow">Completed Practices ({completed.length})</span>
          <h4>Accomplished Items</h4>
          {completed.length === 0 ? (
            <p className="muted" style={{ marginTop: "0.5rem" }}>
              Check off items on the left as you complete them to track your progress here.
            </p>
          ) : (
            <div style={{ marginTop: "0.85rem" }}>
              {completed.map((goal) => (
                <div key={goal.id} className="patient-goal-item completed">
                  <input
                    type="checkbox"
                    className="patient-goal-checkbox"
                    checked={true}
                    onChange={() => handleToggle(goal.id)}
                    aria-label={`Uncheck ${goal.title}`}
                  />
                  <div style={{ flex: 1 }}>
                    <div style={{ fontWeight: 600, textDecoration: "line-through", color: "var(--muted)" }}>
                      {goal.title}
                    </div>
                    {goal.description && (
                      <div className="muted" style={{ fontSize: "0.85rem", marginTop: "0.15rem" }}>
                        {goal.description}
                      </div>
                    )}
                    <span className="pill pill-ok" style={{ fontSize: "0.75rem", marginTop: "0.3rem" }}>
                      ✓ Completed
                    </span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </>
  );
}
