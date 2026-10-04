import { useState, useEffect, type FormEvent } from "react";
import { useAuth } from "../../auth";
import { api, type PatientCheckin as CheckinType } from "../../api";
import Header from "../../components/Header";

const MOOD_EMOJIS: Record<number, { emoji: string; label: string }> = {
  1: { emoji: "😭", label: "Severe Distress" },
  2: { emoji: "😞", label: "Very Low" },
  3: { emoji: "🙁", label: "Struggling" },
  4: { emoji: "😐", label: "Below Baseline" },
  5: { emoji: "🙂", label: "Neutral / Balanced" },
  6: { emoji: "😊", label: "Fairly Good" },
  7: { emoji: "😄", label: "Positive & Grounded" },
  8: { emoji: "🌟", label: "Energetic & Thriving" },
  9: { emoji: "🔥", label: "Optimistic & Strong" },
  10: { emoji: "✨", label: "Exceptional" },
};

export default function PatientCheckin() {
  const { username, name } = useAuth();
  const [checkins, setCheckins] = useState<CheckinType[]>([]);
  const [mood, setMood] = useState(7);
  const [sleep, setSleep] = useState("good");
  const [stress, setStress] = useState("moderate");
  const [notes, setNotes] = useState("");
  const [loading, setLoading] = useState(false);
  const [success, setSuccess] = useState(false);

  const loadCheckins = async () => {
    try {
      const res = await api.getPatientCheckins(username);
      setCheckins(res.checkins || []);
    } catch (e) {
      console.error(e);
    }
  };

  useEffect(() => {
    loadCheckins();
  }, [username]);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    try {
      setLoading(true);
      await api.submitPatientCheckin({
        username,
        patient_name: name || username,
        mood_score: mood,
        sleep_quality: sleep,
        stress_level: stress,
        notes,
      });
      setSuccess(true);
      setNotes("");
      await loadCheckins();
      setTimeout(() => setSuccess(false), 4000);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  return (
    <>
      <Header
        title="Wellness & Mood Check-in"
        subtitle="Log your emotional state, sleep, and stressors so your therapist can tailor your care."
      />

      <div className="grid grid-2">
        <div className="card">
          <span className="eyebrow">Today's Check-in</span>
          <h4>How are you feeling right now?</h4>
          <p className="muted" style={{ marginBottom: "1rem" }}>
            This check-in is shared with your therapist before your next session.
          </p>

          {success && (
            <div className="alert alert-info">
              ✓ Check-in saved! Thank you for prioritizing your self-reflection today.
            </div>
          )}

          <form onSubmit={handleSubmit}>
            <div className="mood-slider-wrap">
              <div className="mood-display">
                <span>Mood Rating: {mood}/10</span>
                <span>{MOOD_EMOJIS[mood]?.emoji} {MOOD_EMOJIS[mood]?.label}</span>
              </div>
              <input
                type="range"
                min="1"
                max="10"
                value={mood}
                onChange={(e) => setMood(Number(e.target.value))}
                style={{ width: "100%", accentColor: "var(--primary)" }}
              />
              <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.75rem", color: "var(--muted)" }}>
                <span>1 (Severe)</span>
                <span>5 (Neutral)</span>
                <span>10 (Optimal)</span>
              </div>
            </div>

            <div className="grid grid-2" style={{ marginTop: "1rem" }}>
              <div className="field">
                <label htmlFor="sleep-select">Sleep Quality</label>
                <select id="sleep-select" value={sleep} onChange={(e) => setSleep(e.target.value)}>
                  <option value="poor">Poor (Interrupted / &lt; 5 hrs)</option>
                  <option value="fair">Fair (Restless)</option>
                  <option value="good">Good (6-8 restful hrs)</option>
                  <option value="great">Great (Deep, restorative)</option>
                </select>
              </div>

              <div className="field">
                <label htmlFor="stress-select">Current Stress / Anxiety</label>
                <select id="stress-select" value={stress} onChange={(e) => setStress(e.target.value)}>
                  <option value="low">Low (Manageable)</option>
                  <option value="moderate">Moderate (Noticeable tension)</option>
                  <option value="high">High (Challenging to focus)</option>
                  <option value="severe">Severe (Overwhelming)</option>
                </select>
              </div>
            </div>

            <div className="field">
              <label htmlFor="checkin-notes">What has been on your mind? (Optional thoughts/journal)</label>
              <textarea
                id="checkin-notes"
                style={{ minHeight: "100px" }}
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Mention any triggers, wins, or reflections since our last conversation..."
              />
            </div>

            <button type="submit" className="btn btn-primary btn-block" disabled={loading}>
              {loading ? "Submitting..." : "Submit Check-in"}
            </button>
          </form>
        </div>

        <div className="card">
          <span className="eyebrow">Previous Check-in History</span>
          <h4>Your Reflection Log</h4>
          {checkins.length === 0 ? (
            <p className="muted" style={{ marginTop: "0.5rem" }}>
              No previous check-ins logged yet. Fill out the form on the left to start tracking your journey.
            </p>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem", marginTop: "0.75rem", maxHeight: "460px", overflowY: "auto" }}>
              {checkins.map((chk) => (
                <div key={chk.id} style={{ border: "1px solid var(--border)", borderRadius: "10px", padding: "0.85rem" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <span style={{ fontWeight: 700, color: "var(--primary)" }}>
                      {MOOD_EMOJIS[chk.mood_score]?.emoji} Mood: {chk.mood_score}/10
                    </span>
                    <span className="muted" style={{ fontSize: "0.8rem" }}>
                      {new Date(chk.created_at).toLocaleDateString()}
                    </span>
                  </div>
                  <div style={{ fontSize: "0.85rem", marginTop: "0.3rem", display: "flex", gap: "0.75rem" }}>
                    <span><strong>Sleep:</strong> {chk.sleep_quality}</span>
                    <span><strong>Stress:</strong> {chk.stress_level}</span>
                  </div>
                  {chk.notes && (
                    <p style={{ fontSize: "0.88rem", marginTop: "0.4rem", color: "var(--text)", background: "#f8fafc", padding: "0.4rem 0.6rem", borderRadius: "6px" }}>
                      "{chk.notes}"
                    </p>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </>
  );
}
