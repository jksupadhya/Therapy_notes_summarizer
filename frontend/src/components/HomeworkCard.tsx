import { useEffect, useState } from "react";
import { api, type PatientGoal } from "../api";

// Therapist's view of a patient's homework (what shows up in their "My Therapy Homework").
export default function HomeworkCard({ username, therapistName }: { username: string; therapistName?: string }) {
  const [goals, setGoals] = useState<PatientGoal[]>([]);
  const [loading, setLoading] = useState(true);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [dueDate, setDueDate] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let alive = true;
    setLoading(true);
    api
      .getPatientGoals(username)
      .then((r) => alive && setGoals(r.goals || []))
      .catch(() => alive && setError("Could not load homework"))
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, [username]);

  const add = async () => {
    if (title.trim().length < 3) {
      setError("Enter what the patient should do (at least 3 characters).");
      return;
    }
    setSaving(true);
    setError("");
    try {
      const g = await api.addPatientGoal({
        username,
        title: title.trim(),
        description: description.trim(),
        due_date: dueDate,
        assigned_by: therapistName,
      });
      setGoals((prev) => [g, ...prev]);
      setTitle("");
      setDescription("");
      setDueDate("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not assign homework");
    } finally {
      setSaving(false);
    }
  };

  const remove = async (id: string) => {
    try {
      await api.deletePatientGoal(id);
      setGoals((prev) => prev.filter((g) => g.id !== id));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not remove homework");
    }
  };

  const done = goals.filter((g) => g.status === "completed").length;

  return (
    <div className="card" style={{ marginBottom: "1rem" }}>
      <span className="eyebrow">
        Therapy Homework {goals.length > 0 && `(${done}/${goals.length} completed)`}
      </span>

      {loading ? (
        <p className="muted" style={{ marginTop: "0.4rem" }}>Loading homework…</p>
      ) : goals.length === 0 ? (
        <p className="muted" style={{ marginTop: "0.4rem" }}>
          No homework assigned yet. Add one below, or it is added automatically when you give homework in a Live Voice
          Chat session with this patient selected.
        </p>
      ) : (
        <ul style={{ listStyle: "none", padding: 0, margin: "0.6rem 0" }}>
          {goals.map((g) => (
            <li
              key={g.id}
              style={{ display: "flex", gap: "0.6rem", alignItems: "flex-start", padding: "0.45rem 0", borderBottom: "1px solid var(--border)" }}
            >
              <span aria-label={g.status === "completed" ? "Completed" : "Pending"}>{g.status === "completed" ? "✅" : "⬜"}</span>
              <div style={{ flex: 1 }}>
                <div style={{ fontWeight: 600, textDecoration: g.status === "completed" ? "line-through" : "none" }}>{g.title}</div>
                <div className="muted" style={{ fontSize: "0.8rem" }}>
                  {[g.category, g.due_date ? `due ${g.due_date}` : null, g.source === "session" ? "from session" : g.source === "sample" ? "⚠️ sample – review" : null]
                    .filter(Boolean)
                    .join(" · ")}
                </div>
              </div>
              <button className="btn btn-secondary btn-sm" onClick={() => remove(g.id)} title="Remove this homework">
                🗑️
              </button>
            </li>
          ))}
        </ul>
      )}

      <div className="field" style={{ marginTop: "0.5rem" }}>
        <label htmlFor={`hw-title-${username}`}>Assign homework</label>
        <input
          id={`hw-title-${username}`}
          type="text"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && add()}
          placeholder="e.g. Practice 4-7-8 breathing twice a day"
        />
      </div>
      <div className="reg-grid">
        <div className="field">
          <label htmlFor={`hw-desc-${username}`}>Details (optional)</label>
          <input
            id={`hw-desc-${username}`}
            type="text"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="How / why"
          />
        </div>
        <div className="field">
          <label htmlFor={`hw-due-${username}`}>Due date (optional)</label>
          <input id={`hw-due-${username}`} type="date" value={dueDate} onChange={(e) => setDueDate(e.target.value)} />
        </div>
      </div>
      {error && (
        <div className="alert alert-error" role="alert">
          {error}
        </div>
      )}
      <button className="btn btn-primary btn-sm" onClick={add} disabled={saving}>
        {saving ? <span className="spinner" /> : "+ Assign to patient"}
      </button>
    </div>
  );
}
