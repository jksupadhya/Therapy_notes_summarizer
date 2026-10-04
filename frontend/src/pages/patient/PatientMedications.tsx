import { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../../auth";
import { api, type PatientMedication } from "../../api";
import Header from "../../components/Header";

export default function PatientMedications() {
  const { username } = useAuth();
  const navigate = useNavigate();
  const [medications, setMedications] = useState<PatientMedication[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function loadMeds() {
      try {
        setLoading(true);
        const res = await api.getPatientMedications(username);
        setMedications(res.medications || []);
      } catch (e) {
        console.error(e);
      } finally {
        setLoading(false);
      }
    }
    loadMeds();
  }, [username]);

  return (
    <>
      <Header
        title="My Medications & Regimen"
        subtitle="Current prescribed medications, dosage schedule, and special instructions."
      />

      {loading ? (
        <div className="card muted">Loading medication details...</div>
      ) : medications.length === 0 ? (
        <div className="card" style={{ padding: "2rem" }}>
          <p className="muted">No active medications recorded on your file.</p>
        </div>
      ) : (
        <div className="grid grid-2">
          {medications.map((med) => (
            <div key={med.id} className="card">
              <span className="eyebrow" style={{ color: "#0891b2" }}>Prescription</span>
              <h4>{med.medication_name}</h4>
              <div style={{ margin: "0.6rem 0", display: "flex", gap: "0.75rem", flexWrap: "wrap" }}>
                <span className="pill pill-ok">Dosage: {med.dosage}</span>
                <span className="pill" style={{ background: "#e0f2fe", color: "#0369a1" }}>Frequency: {med.frequency}</span>
              </div>
              <div style={{ marginTop: "0.75rem", fontSize: "0.9rem" }}>
                <strong>Instructions:</strong>
                <p style={{ marginTop: "0.25rem", color: "var(--text)" }}>{med.instructions || "Take as directed by your clinician."}</p>
              </div>
              <div style={{ marginTop: "0.5rem", display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.5rem" }}>
                <span style={{ fontSize: "0.8rem", color: "var(--muted)" }}>
                  Prescribed by: <strong>{med.prescribed_by || "Clinical Staff"}</strong>
                </span>
                <button
                  className="btn btn-secondary btn-sm"
                  onClick={() => navigate("/patient/messages")}
                  style={{ fontSize: "0.78rem", padding: "0.2rem 0.6rem" }}
                >
                  💬 Message Doctor
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      <div className="alert alert-info" style={{ marginTop: "1.5rem" }}>
        ⚠️ <strong>Important Medical Notice:</strong> Never alter or discontinue psychiatric medications without consulting your prescribing healthcare provider. If you experience adverse side effects, message your clinic or seek urgent care immediately.
      </div>
    </>
  );
}
