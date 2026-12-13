import { useEffect, useMemo, useRef, useState } from "react";
import { useAuth } from "../auth";
import { api, type DoctorProfile } from "../api";
import Avatar from "../components/Avatar";
import PhoneInput from "../components/PhoneInput";
import { MAX_PHOTO_INPUT_BYTES, resizeToSquareJpeg } from "../imageUtils";

type Key = keyof DoctorProfile;

const FIELDS: Array<{ key: Key; label: string; type?: string; wide?: boolean; multiline?: boolean; hint?: string }> = [
  { key: "title", label: "Title", hint: "e.g. Dr." },
  { key: "specialty", label: "Specialty", hint: "e.g. Clinical Psychologist" },
  { key: "qualifications", label: "Qualifications", wide: true, hint: "e.g. PhD Clinical Psychology, MSc Counselling" },
  { key: "license_number", label: "Licence / registration no." },
  { key: "experience_years", label: "Years of experience", type: "number" },
  { key: "clinic_name", label: "Clinic or hospital" },
  { key: "phone", label: "Phone", type: "tel" },
  { key: "languages", label: "Languages spoken", hint: "e.g. English, Hindi, Kannada" },
  { key: "working_hours", label: "Working hours", hint: "e.g. Mon-Fri 9:00-17:00" },
  { key: "bio", label: "About me", wide: true, multiline: true },
];

export default function DoctorProfilePage() {
  const { token, username, name, setPhoto: setSharedPhoto } = useAuth();
  const [profile, setProfile] = useState<DoctorProfile>({});
  const [email, setEmail] = useState("");
  const [photo, setPhoto] = useState("");
  const [draft, setDraft] = useState<Record<string, string>>({});
  const [editing, setEditing] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!token) return;
    let cancelled = false;
    setLoading(true);
    api
      .getMyDoctorProfile(token)
      .then((res) => {
        if (cancelled) return;
        setProfile(res.profile || {});
        setEmail(res.email || "");
        setPhoto(res.photo || "");
      })
      .catch((e) => !cancelled && setError(e instanceof Error ? e.message : "Could not load your profile"))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, [token]);

  const savePhoto = async (next: string) => {
    setBusy(true);
    setError("");
    try {
      const res = await api.updateMyPhoto(token || "", next);
      setPhoto(res.photo);
      setSharedPhoto(res.photo);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save your photo");
    } finally {
      setBusy(false);
    }
  };

  const onPick = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    if (!file.type.startsWith("image/")) return setError("Please choose an image file (JPEG, PNG or WebP).");
    if (file.size > MAX_PHOTO_INPUT_BYTES) return setError("That image is too large. Please choose one under 8 MB.");
    try {
      await savePhoto(await resizeToSquareJpeg(file));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not use that image.");
    }
  };

  const startEdit = () => {
    setDraft(Object.fromEntries(FIELDS.map((f) => [f.key, profile[f.key] != null ? String(profile[f.key]) : ""])));
    setError("");
    setSaved(false);
    setEditing(true);
  };

  const save = async () => {
    setSaving(true);
    setError("");
    try {
      const body: DoctorProfile = {};
      for (const f of FIELDS) {
        const v = (draft[f.key] || "").trim();
        if (v) (body as Record<string, string | number>)[f.key] = f.key === "experience_years" ? Number(v) : v;
      }
      const res = await api.updateMyDoctorProfile(token || "", body);
      setProfile(res.profile);
      setEditing(false);
      setSaved(true);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save your profile");
    } finally {
      setSaving(false);
    }
  };

  const { percent, missing } = useMemo(() => {
    const items: Array<[string, boolean]> = [
      ["profile picture", !!photo],
      ["specialty", !!profile.specialty],
      ["qualifications", !!profile.qualifications],
      ["licence number", !!profile.license_number],
      ["experience", profile.experience_years != null],
      ["clinic", !!profile.clinic_name],
      ["phone", !!profile.phone],
      ["working hours", !!profile.working_hours],
      ["about me", !!profile.bio],
    ];
    return {
      percent: Math.round((items.filter(([, ok]) => ok).length / items.length) * 100),
      missing: items.filter(([, ok]) => !ok).map(([l]) => l),
    };
  }, [profile, photo]);

  const displayName = `${profile.title ? profile.title + " " : ""}${name || username}`.trim();
  const chips = [
    profile.specialty || "",
    profile.experience_years != null ? `${profile.experience_years} yrs experience` : "",
    profile.clinic_name || "",
    profile.languages || "",
  ].filter(Boolean);

  if (loading) return <div className="muted">Loading your profile...</div>;

  return (
    <>
      {error && !editing && (
        <div className="alert alert-error" role="alert">
          {error}
        </div>
      )}

      <section className="card profile-hero" aria-label="Profile summary">
        <div className="profile-banner" aria-hidden="true" />
        <div className="profile-hero-body">
          <div className="profile-hero-avatar">
            <Avatar name={name || username} photo={photo} size={112} />
          </div>
          <div className="profile-hero-main">
            <span className="eyebrow" style={{ marginBottom: 0 }}>Clinician profile</span>
            <h2>{displayName}</h2>
            <div className="muted" style={{ fontSize: "0.9rem" }}>
              @{username}
              {email && ` · ${email}`}
            </div>
            {chips.length > 0 && (
              <div className="chip-row">
                {chips.map((c) => (
                  <span className="chip" key={c}>
                    {c}
                  </span>
                ))}
              </div>
            )}
          </div>
          <div className="profile-actions">
            <input ref={fileRef} type="file" accept="image/jpeg,image/png,image/webp" hidden onChange={onPick} />
            <button className="btn btn-primary btn-sm" onClick={() => fileRef.current?.click()} disabled={busy}>
              {busy ? <span className="spinner" /> : photo ? "Change picture" : "Upload picture"}
            </button>
            {photo && (
              <button className="btn btn-secondary btn-sm" onClick={() => savePhoto("")} disabled={busy}>
                Remove
              </button>
            )}
          </div>
        </div>

        <div className="profile-completeness">
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.85rem", marginBottom: "0.35rem" }}>
            <strong>Profile completeness</strong>
            <span className="muted">{percent}%</span>
          </div>
          <div className="meter" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={percent} aria-label="Profile completeness">
            <span style={{ width: `${percent}%` }} />
          </div>
          <p className="muted" style={{ fontSize: "0.8rem", margin: "0.4rem 0 0" }}>
            {missing.length === 0 ? "Your profile is complete." : `Still to add: ${missing.join(", ")}.`}
          </p>
        </div>
      </section>

      <div className="card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "0.5rem" }}>
          <span className="eyebrow">Professional details</span>
          {!editing && (
            <button className="btn btn-secondary btn-sm" onClick={startEdit}>
              {Object.keys(profile).length === 0 ? "+ Add details" : "✏️ Edit"}
            </button>
          )}
        </div>

        {saved && !editing && (
          <div className="alert alert-info" role="status" style={{ marginTop: "0.5rem" }}>
            Profile saved.
          </div>
        )}

        {editing ? (
          <>
            <div className="reg-grid" style={{ marginTop: "0.6rem" }}>
              {FIELDS.map((f) => (
                <div className="field" key={f.key} style={f.wide ? { gridColumn: "1 / -1" } : undefined}>
                  <label htmlFor={`dp-${f.key}`}>{f.label}</label>
                  {f.type === "tel" ? (
                    <PhoneInput
                      id={`dp-${f.key}`}
                      value={draft[f.key] || ""}
                      onChange={(v) => setDraft((d) => ({ ...d, [f.key]: v }))}
                    />
                  ) : f.multiline ? (
                    <textarea
                      id={`dp-${f.key}`}
                      rows={4}
                      maxLength={1000}
                      value={draft[f.key] || ""}
                      onChange={(e) => setDraft((d) => ({ ...d, [f.key]: e.target.value }))}
                    />
                  ) : (
                    <input
                      id={`dp-${f.key}`}
                      type={f.type || "text"}
                      placeholder={f.hint}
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
        ) : Object.keys(profile).length === 0 ? (
          <p className="muted" style={{ marginTop: "0.4rem" }}>
            No professional details yet. Add your specialty, qualifications and working hours so patients know who is caring for them.
          </p>
        ) : (
          <dl className="reg-grid" style={{ marginTop: "0.6rem", fontSize: "0.9rem" }}>
            {FIELDS.filter((f) => profile[f.key] != null && profile[f.key] !== "").map((f) => (
              <div key={f.key} style={f.wide ? { gridColumn: "1 / -1" } : undefined}>
                <dt className="muted">{f.label}</dt>
                <dd style={{ margin: 0, fontWeight: 600, whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
                  {String(profile[f.key])}
                </dd>
              </div>
            ))}
          </dl>
        )}
      </div>
    </>
  );
}
