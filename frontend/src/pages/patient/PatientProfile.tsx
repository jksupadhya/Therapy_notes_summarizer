import { useEffect, useMemo, useRef, useState } from "react";
import { useAuth } from "../../auth";
import { api, type PatientProfile as Profile } from "../../api";
import Avatar from "../../components/Avatar";
import LabDocuments from "../../components/LabDocuments";
import { MAX_PHOTO_INPUT_BYTES, resizeToSquareJpeg } from "../../imageUtils";
import PatientProfileCard, { profileAge } from "../../components/PatientProfileCard";

/** What counts toward "profile completeness", with a plain-language label for the hint. */
const COMPLETENESS: Array<{ label: string; done: (p: Profile, hasPhoto: boolean) => boolean }> = [
  { label: "profile picture", done: (_p, hasPhoto) => hasPhoto },
  { label: "age or date of birth", done: (p) => p.age != null || !!p.date_of_birth },
  { label: "gender", done: (p) => !!p.gender },
  { label: "phone", done: (p) => !!p.phone },
  { label: "address", done: (p) => !!p.address },
  { label: "occupation", done: (p) => !!p.occupation },
  { label: "blood group", done: (p) => !!p.blood_group },
  { label: "allergies", done: (p) => !!p.allergies },
  { label: "medical conditions", done: (p) => !!p.medical_conditions },
  { label: "emergency contact", done: (p) => !!p.emergency_contact_name && !!p.emergency_contact_phone },
];

export default function PatientProfile() {
  const { token, username, name, setPhoto: setSharedPhoto } = useAuth();
  const [profile, setProfile] = useState<Profile>({});
  const [email, setEmail] = useState("");
  const [photo, setPhoto] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!token) return;
    let cancelled = false;
    setLoading(true);
    api
      .getMyProfile(token)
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

  const { percent, missing } = useMemo(() => {
    const results = COMPLETENESS.map((c) => ({ label: c.label, ok: c.done(profile, !!photo) }));
    const done = results.filter((r) => r.ok).length;
    return {
      percent: Math.round((done / results.length) * 100),
      missing: results.filter((r) => !r.ok).map((r) => r.label),
    };
  }, [profile, photo]);

  const displayName = name || username;
  const age = profileAge(profile);
  const chips = [
    age != null ? `${age} years` : "",
    profile.gender || "",
    profile.blood_group ? `Blood group ${profile.blood_group}` : "",
    profile.phone || "",
  ].filter(Boolean);

  if (loading) return <div className="muted">Loading your profile...</div>;

  return (
    <>
      {error && (
        <div className="alert alert-error" role="alert">
          {error}
        </div>
      )}

      <section className="card profile-hero" aria-label="Profile summary">
        <div className="profile-banner" aria-hidden="true" />
        <div className="profile-hero-body">
          <div className="profile-hero-avatar">
            <Avatar name={displayName} photo={photo} size={112} />
          </div>
          <div className="profile-hero-main">
            <span className="eyebrow" style={{ marginBottom: 0 }}>My Profile</span>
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
            {missing.length === 0
              ? "Your profile is complete. Your care team has everything they need."
              : `Still to add: ${missing.join(", ")}. A fuller profile helps your care team look after you.`}
          </p>
        </div>
      </section>

      <div className="profile-grid">
        <PatientProfileCard
          username={username}
          profile={profile}
          onSaved={setProfile}
          save={(body) => api.updateMyProfile(token || "", body)}
        />
        <LabDocuments token={token || ""} username={username} viewer="patient" />
      </div>
    </>
  );
}
