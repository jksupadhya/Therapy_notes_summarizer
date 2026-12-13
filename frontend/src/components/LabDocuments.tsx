import { useEffect, useRef, useState } from "react";
import { api, type PatientDocument } from "../api";

const MAX_BYTES = 5 * 1024 * 1024;

function formatSize(n: number): string {
  return n >= 1024 * 1024 ? `${(n / 1024 / 1024).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`;
}

/**
 * Lab report documents on a patient's profile.
 * - viewer="staff": the clinician uploads, views and deletes the reports of `username`.
 * - viewer="patient": the patient can only download their own reports (no upload, no delete).
 */
export default function LabDocuments({
  token,
  username,
  viewer,
}: {
  token: string;
  username: string;
  viewer: "patient" | "staff";
}) {
  const isStaff = viewer === "staff";
  const [docs, setDocs] = useState<PatientDocument[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [title, setTitle] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);

  const fileUrl = (d: PatientDocument) =>
    isStaff
      ? `/api/patients/${encodeURIComponent(username)}/documents/${encodeURIComponent(d.id)}/file`
      : `/api/patient/documents/${encodeURIComponent(d.id)}/file`;

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError("");
    (isStaff ? api.getPatientDocuments(token, username) : api.getMyDocuments(token))
      .then((list) => !cancelled && setDocs(list))
      .catch((e) => !cancelled && setError(e instanceof Error ? e.message : "Could not load documents"))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, [token, username, isStaff]);

  /** Patient: save the file to the computer. */
  const download = async (d: PatientDocument) => {
    try {
      const blob = await api.fetchDocumentBlob(token, fileUrl(d));
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = d.filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 10_000);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not download the document");
    }
  };

  /** Clinician: open in a new tab. */
  const open = async (d: PatientDocument) => {
    // Open the tab first so the browser's popup blocker allows it, then fill it in.
    const win = window.open("", "_blank");
    try {
      const blob = await api.fetchDocumentBlob(token, fileUrl(d));
      const url = URL.createObjectURL(blob);
      if (win) win.location.href = url;
      else window.location.href = url;
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch (e) {
      win?.close();
      setError(e instanceof Error ? e.message : "Could not open the document");
    }
  };

  const onPick = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    if (file.size > MAX_BYTES) return setError("That file is too large. The limit is 5 MB.");
    setBusy(true);
    setError("");
    try {
      const doc = await api.uploadPatientDocument(token, username, file, title.trim());
      setDocs((list) => [doc, ...list]);
      setTitle("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not upload the document");
    } finally {
      setBusy(false);
    }
  };

  const remove = async (d: PatientDocument) => {
    if (!window.confirm(`Delete "${d.title}"? This cannot be undone.`)) return;
    try {
      await api.deletePatientDocument(token, username, d.id);
      setDocs((list) => list.filter((x) => x.id !== d.id));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not delete the document");
    }
  };

  return (
    <div className="card" style={{ marginBottom: "1rem" }}>
      <span className="eyebrow">Lab report documents</span>

      {isStaff && (
        <>
          <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", alignItems: "flex-end", marginTop: "0.6rem" }}>
            <div className="field" style={{ flex: "1 1 200px", margin: 0 }}>
              <label htmlFor="doc-title">Title (optional)</label>
              <input
                id="doc-title"
                value={title}
                maxLength={120}
                placeholder="e.g. Blood test, 12 Nov"
                onChange={(e) => setTitle(e.target.value)}
              />
            </div>
            <input
              ref={fileRef}
              type="file"
              accept=".pdf,.png,.jpg,.jpeg,.webp,.txt,application/pdf,image/*,text/plain"
              hidden
              onChange={onPick}
            />
            <button className="btn btn-primary btn-sm" onClick={() => fileRef.current?.click()} disabled={busy}>
              {busy ? <span className="spinner" /> : "+ Upload lab report"}
            </button>
          </div>
          <p className="muted" style={{ fontSize: "0.8rem", margin: "0.4rem 0 0" }}>
            PDF, JPEG, PNG, WebP or text, up to 5 MB. The patient can download it from their profile.
          </p>
        </>
      )}
      {!isStaff && (
        <p className="muted" style={{ fontSize: "0.8rem", margin: "0.4rem 0 0" }}>
          Reports added by your care team. You can download them here.
        </p>
      )}

      {error && (
        <div className="alert alert-error" role="alert" style={{ marginTop: "0.6rem" }}>
          {error}
        </div>
      )}

      {loading ? (
        <p className="muted" style={{ marginTop: "0.6rem" }}>Loading documents...</p>
      ) : docs.length === 0 ? (
        <p className="muted" style={{ marginTop: "0.6rem" }}>
          {isStaff ? "No lab reports uploaded for this patient yet." : "No lab reports have been added yet."}
        </p>
      ) : (
        <ul style={{ listStyle: "none", padding: 0, margin: "0.6rem 0 0" }}>
          {docs.map((d) => (
            <li
              key={d.id}
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                gap: "0.5rem",
                padding: "0.55rem 0",
                borderTop: "1px solid var(--border)",
              }}
            >
              <div style={{ minWidth: 0 }}>
                <div style={{ fontWeight: 600, overflowWrap: "anywhere" }}>📄 {d.title}</div>
                <div className="muted" style={{ fontSize: "0.8rem" }}>
                  {d.filename} · {formatSize(d.size)} · {new Date(d.uploaded_at).toLocaleDateString()}
                  {d.uploaded_by ? ` · by ${d.uploaded_by}` : ""}
                </div>
              </div>
              <div style={{ display: "flex", gap: "0.4rem", flex: "none" }}>
                {isStaff ? (
                  <>
                    <button className="btn btn-secondary btn-sm" onClick={() => open(d)}>
                      View
                    </button>
                    <button className="btn btn-secondary btn-sm" onClick={() => remove(d)}>
                      Delete
                    </button>
                  </>
                ) : (
                  <button className="btn btn-primary btn-sm" onClick={() => download(d)}>
                    Download
                  </button>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
