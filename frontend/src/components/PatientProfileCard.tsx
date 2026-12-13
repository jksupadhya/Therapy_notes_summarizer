import { useState } from "react";
import { api, type PatientProfile } from "../api";
import PhoneInput from "./PhoneInput";

const FIELDS: Array<{ key: keyof PatientProfile; label: string; type?: string; options?: string[] }> = [
  { key: "date_of_birth", label: "Date of birth", type: "date" },
  { key: "age", label: "Age", type: "number" },
  { key: "gender", label: "Gender", options: ["Female", "Male", "Non-binary", "Other", "prefer not to say"] },
  { key: "phone", label: "Phone", type: "tel" },
  { key: "address", label: "Address" },
  { key: "occupation", label: "Occupation" },
  { key: "marital_status", label: "Marital status", options: ["Single", "Married", "Divorced", "Widowed", "Separated"] },
  { key: "blood_group", label: "Blood group", options: ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"] },
  { key: "allergies", label: "Allergies" },
  { key: "medical_conditions", label: "Medical conditions" },
  { key: "emergency_contact_name", label: "Emergency contact" },
  { key: "emergency_contact_phone", label: "Emergency phone", type: "tel" },
  { key: "profile_note", label: "Profile note" },
];

/** Current age: from date of birth when known (stays correct over time), else stored age. */
export function profileAge(p?: PatientProfile): number | null {
  if (p?.date_of_birth) {
    const d = new Date(p.date_of_birth + "T00:00:00");
    const t = new Date();
    let a = t.getFullYear() - d.getFullYear();
    if (t.getMonth() < d.getMonth() || (t.getMonth() === d.getMonth() && t.getDate() < d.getDate())) a--;
    return a;
  }
  return p?.age ?? null;
}

export default function PatientProfileCard({
  username,
  profile,
  onSaved,
  save: saveProfile,
}: {
  username: string;
  profile?: PatientProfile;
  onSaved?: (p: PatientProfile) => void;
  /** Custom saver (the patient's own token-based endpoint). Defaults to the clinician endpoint. */
  save?: (body: PatientProfile) => Promise<{ profile: PatientProfile }>;
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const p = profile || {};
  const age = profileAge(p);
  const empty = Object.keys(p).length === 0;

  const startEdit = () => {
    setDraft(Object.fromEntries(FIELDS.map((f) => [f.key, p[f.key] != null ? String(p[f.key]) : ""])));
    setError("");
    setEditing(true);
  };

  const save = async () => {
    setSaving(true);
    setError("");
    try {
      const body: PatientProfile = {};
      for (const f of FIELDS) {
        const v = (draft[f.key] || "").trim();
        if (v) (body as Record<string, string | number>)[f.key] = f.key === "age" ? Number(v) : v;
      }
      const res = saveProfile ? await saveProfile(body) : await api.updatePatientProfile(username, body);
      onSaved?.(res.profile);
      setEditing(false);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save profile");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="card" style={{ marginBottom: "1rem" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "0.5rem" }}>
        <span className="eyebrow">Personal &amp; Medical Details</span>
        {!editing && (
          <button className="btn btn-secondary btn-sm" onClick={startEdit}>
            {empty ? "+ Add details" : "✏️ Edit"}
          </button>
        )}
      </div>

      {editing ? (
        <>
          <div className="reg-grid" style={{ marginTop: "0.6rem" }}>
            {FIELDS.map((f) => (
              <div className="field" key={f.key}>
                <label htmlFor={`pp-${f.key}`}>{f.label}</label>
                {f.type === "tel" ? (
                  <PhoneInput
                    id={`pp-${f.key}`}
                    value={draft[f.key] || ""}
                    onChange={(v) => setDraft((d) => ({ ...d, [f.key]: v }))}
                  />
                ) : f.options ? (
                  <select
                    id={`pp-${f.key}`}
                    value={draft[f.key] || ""}
                    onChange={(e) => setDraft((d) => ({ ...d, [f.key]: e.target.value }))}
                  >
                    <option value="">—</option>
                    {f.options.map((o) => (
                      <option key={o} value={o}>
                        {o}
                      </option>
                    ))}
                  </select>
                ) : (
                  <input
                    id={`pp-${f.key}`}
                    type={f.type || "text"}
                    value={draft[f.key] || ""}
                    onChange={(e) => setDraft((d) => ({ ...d, [f.key]: e.target.value }))}
                  />
                )}
              </div>
            ))}
          </div>
          {error && (
            <div className="alert alert-error" role="alert">
              {error}
            </div>
          )}
          <div style={{ display: "flex", gap: "0.5rem", justifyContent: "flex-end" }}>
            <button className="btn btn-secondary btn-sm" onClick={() => setEditing(false)} disabled={saving}>
              Cancel
            </button>
            <button className="btn btn-primary btn-sm" onClick={save} disabled={saving}>
              {saving ? <span className="spinner" /> : "Save details"}
            </button>
          </div>
        </>
      ) : empty ? (
        <p className="muted" style={{ marginTop: "0.4rem" }}>
          No personal details on file (registered before details were collected).
        </p>
      ) : (
        <dl className="reg-grid" style={{ marginTop: "0.6rem", fontSize: "0.9rem" }}>
          <div>
            <dt className="muted">Age</dt>
            <dd style={{ margin: 0, fontWeight: 600 }}>
              {age != null ? `${age} years` : "—"}
              {p.date_of_birth && <span className="muted" style={{ fontWeight: 400 }}> (born {p.date_of_birth})</span>}
            </dd>
          </div>
          {FIELDS.filter((f) => f.key !== "age" && f.key !== "date_of_birth").map((f) => (
            <div key={f.key} style={{ marginBottom: "0.4rem" }}>
              <dt className="muted">{f.label}</dt>
              <dd style={{ margin: 0 }}>{p[f.key] ? String(p[f.key]) : "—"}</dd>
            </div>
          ))}
        </dl>
      )}
    </div>
  );
}
