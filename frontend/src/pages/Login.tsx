import { useState, type FormEvent } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import Header from "../components/Header";

type PortalType = "admin" | "patient";
type PatientMode = "signin" | "register";

export default function Login() {
  const { login } = useAuth();
  const [portal, setPortal] = useState<PortalType>("patient");
  const [patientMode, setPatientMode] = useState<PatientMode>("signin");

  // Clinical / Admin fields
  const [adminUser, setAdminUser] = useState("");
  const [adminPass, setAdminPass] = useState("");

  // Patient Sign-in fields
  const [patientUser, setPatientUser] = useState("");
  const [patientPass, setPatientPass] = useState("");

  // Patient Registration fields
  const [regName, setRegName] = useState("");
  const [regUser, setRegUser] = useState("");
  const [regPass, setRegPass] = useState("");
  const [regEmail, setRegEmail] = useState("");

  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  // Clinical / Admin Login
  async function handleAdminLogin(e: FormEvent) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const res = await api.login(adminUser, adminPass, "admin");
      login(res.token, res.username, res.name, res.role);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Staff authentication failed.");
    } finally {
      setLoading(false);
    }
  }

  // Patient Login
  async function handlePatientLogin(e: FormEvent) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const res = await api.login(patientUser, patientPass, "patient");
      login(res.token, res.username, res.name, res.role);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Patient sign-in failed.");
    } finally {
      setLoading(false);
    }
  }

  // Patient Registration
  async function handlePatientRegister(e: FormEvent) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const res = await api.register({
        name: regName,
        username: regUser,
        password: regPass,
        role: "patient",
        email: regEmail,
      });
      login(res.token, res.username, res.name, res.role);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Registration failed.");
    } finally {
      setLoading(false);
    }
  }

  // 1-Click quick login
  async function quickLogin(u: string, p: string, targetPortal: PortalType) {
    setError("");
    setLoading(true);
    try {
      const res = await api.login(u, p, targetPortal);
      login(res.token, res.username, res.name, res.role);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign-in failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="login-wrap">
      <div className="login-card" style={{ maxWidth: "480px" }}>
        <Header
          title="Therapy Notes & Care Portal"
          subtitle="Enterprise Health Records & Client Care Gateway"
        />

        {/* Portal Selector Tabs */}
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "1fr 1fr",
            gap: "0.5rem",
            marginBottom: "1.25rem",
            background: "#e2e8f0",
            padding: "0.35rem",
            borderRadius: "12px",
          }}
        >
          <button
            type="button"
            className="btn"
            style={{
              padding: "0.6rem 0.5rem",
              background: portal === "patient" ? "var(--surface)" : "transparent",
              color: portal === "patient" ? "#047857" : "var(--muted)",
              fontWeight: portal === "patient" ? 700 : 500,
              boxShadow: portal === "patient" ? "0 2px 6px rgba(0,0,0,0.08)" : "none",
              border: "none",
              borderRadius: "9px",
            }}
            onClick={() => {
              setPortal("patient");
              setError("");
            }}
          >
            🌱 Client & Patient
          </button>
          <button
            type="button"
            className="btn"
            style={{
              padding: "0.6rem 0.5rem",
              background: portal === "admin" ? "var(--surface)" : "transparent",
              color: portal === "admin" ? "var(--primary-dark)" : "var(--muted)",
              fontWeight: portal === "admin" ? 700 : 500,
              boxShadow: portal === "admin" ? "0 2px 6px rgba(0,0,0,0.08)" : "none",
              border: "none",
              borderRadius: "9px",
            }}
            onClick={() => {
              setPortal("admin");
              setError("");
            }}
          >
            🔐 Clinical & Admin
          </button>
        </div>

        {/* ── CLINICAL & ADMIN STAFF PORTAL ── */}
        {portal === "admin" && (
          <div className="card" style={{ borderTop: "4px solid var(--primary)" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.5rem" }}>
              <span className="eyebrow" style={{ color: "var(--primary-dark)" }}>Staff Gateway</span>
              <span className="role-badge role-badge-therapist">🔒 HIPAA Secure</span>
            </div>
            <h3>Clinician & Admin Sign-in</h3>
            <p className="muted" style={{ fontSize: "0.9rem", marginBottom: "1rem" }}>
              Restricted to authorized medical providers, therapists, and staff.
            </p>

            <form onSubmit={handleAdminLogin}>
              <div className="field">
                <label htmlFor="admin-user">Staff ID / Username</label>
                <input
                  id="admin-user"
                  type="text"
                  autoComplete="username"
                  value={adminUser}
                  onChange={(e) => setAdminUser(e.target.value)}
                  placeholder="e.g. dr_smith or admin"
                  required
                />
              </div>

              <div className="field">
                <label htmlFor="admin-pass">Password</label>
                <input
                  id="admin-pass"
                  type="password"
                  autoComplete="current-password"
                  value={adminPass}
                  onChange={(e) => setAdminPass(e.target.value)}
                  placeholder="Enter staff password"
                  required
                />
              </div>

              {error && (
                <div className="alert alert-error" role="alert">
                  {error}
                </div>
              )}

              <button className="btn btn-primary btn-block" type="submit" disabled={loading}>
                {loading ? <span className="spinner" /> : "Authenticate as Staff"}
              </button>
            </form>

            <div className="demo-box" style={{ marginTop: "1.25rem" }}>
              <div className="demo-box-title">⚡ Quick Clinical Demos</div>
              <div className="demo-btns">
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => quickLogin("dr_smith", "therapist123", "admin")}
                  disabled={loading}
                >
                  🩺 Dr. Smith (PsyD)
                </button>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => quickLogin("admin", "admin123", "admin")}
                  disabled={loading}
                >
                  🔑 Clinic Admin
                </button>
              </div>
            </div>

            <div style={{ marginTop: "1rem", textAlign: "center", fontSize: "0.78rem", color: "var(--muted)" }}>
              🛡️ Protected by 256-bit JWT cryptographic signatures & brute-force account lockout.
            </div>
          </div>
        )}

        {/* ── CLIENT & PATIENT PORTAL ── */}
        {portal === "patient" && (
          <div className="card" style={{ borderTop: "4px solid #059669" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.5rem" }}>
              <span className="eyebrow" style={{ color: "#059669" }}>Client Gateway</span>
              <span className="role-badge role-badge-patient">🌱 Patient Space</span>
            </div>

            {/* Patient Mode Tabs (Sign In vs Register) */}
            <div className="auth-tabs" style={{ marginBottom: "1rem" }}>
              <button
                type="button"
                className={`auth-tab ${patientMode === "signin" ? "active" : ""}`}
                onClick={() => {
                  setPatientMode("signin");
                  setError("");
                }}
              >
                Sign In
              </button>
              <button
                type="button"
                className={`auth-tab ${patientMode === "register" ? "active" : ""}`}
                onClick={() => {
                  setPatientMode("register");
                  setError("");
                }}
              >
                New Patient Sign Up
              </button>
            </div>

            {patientMode === "signin" ? (
              <>
                <h3>Welcome back</h3>
                <p className="muted" style={{ fontSize: "0.9rem", marginBottom: "1rem" }}>
                  Sign in to view your appointments, homework practices, and log your daily check-in.
                </p>

                <form onSubmit={handlePatientLogin}>
                  <div className="field">
                    <label htmlFor="patient-user">Patient Username</label>
                    <input
                      id="patient-user"
                      type="text"
                      autoComplete="username"
                      value={patientUser}
                      onChange={(e) => setPatientUser(e.target.value)}
                      placeholder="e.g. patient_alex"
                      required
                    />
                  </div>

                  <div className="field">
                    <label htmlFor="patient-pass">Password</label>
                    <input
                      id="patient-pass"
                      type="password"
                      autoComplete="current-password"
                      value={patientPass}
                      onChange={(e) => setPatientPass(e.target.value)}
                      placeholder="Enter password"
                      required
                    />
                  </div>

                  {error && (
                    <div className="alert alert-error" role="alert">
                      {error}
                    </div>
                  )}

                  <button
                    className="btn btn-primary btn-block"
                    type="submit"
                    style={{ background: "#059669", borderColor: "#059669" }}
                    disabled={loading}
                  >
                    {loading ? <span className="spinner" /> : "Sign in to Patient Portal"}
                  </button>
                </form>

                <div className="demo-box" style={{ marginTop: "1.25rem" }}>
                  <div className="demo-box-title">⚡ Quick Patient Demo</div>
                  <button
                    type="button"
                    className="btn btn-secondary btn-block btn-sm"
                    onClick={() => quickLogin("patient_alex", "patient123", "patient")}
                    disabled={loading}
                  >
                    🌱 Sign in as Alex Johnson (Demo Patient)
                  </button>
                </div>
              </>
            ) : (
              <>
                <h3>Patient Registration</h3>
                <p className="muted" style={{ fontSize: "0.9rem", marginBottom: "1rem" }}>
                  Create your personal therapy and wellness account.
                </p>

                <form onSubmit={handlePatientRegister}>
                  <div className="field">
                    <label htmlFor="reg-name">Your Full Name</label>
                    <input
                      id="reg-name"
                      type="text"
                      value={regName}
                      onChange={(e) => setRegName(e.target.value)}
                      placeholder="e.g. Jordan Lee"
                      required
                    />
                  </div>

                  <div className="field">
                    <label htmlFor="reg-user">Choose a Username</label>
                    <input
                      id="reg-user"
                      type="text"
                      autoComplete="username"
                      value={regUser}
                      onChange={(e) => setRegUser(e.target.value)}
                      placeholder="e.g. jordan_lee"
                      required
                    />
                  </div>

                  <div className="field">
                    <label htmlFor="reg-pass">Create a Password</label>
                    <input
                      id="reg-pass"
                      type="password"
                      autoComplete="new-password"
                      value={regPass}
                      onChange={(e) => setRegPass(e.target.value)}
                      placeholder="Minimum 6 characters"
                      required
                    />
                  </div>

                  <div className="field">
                    <label htmlFor="reg-email">Email (Optional)</label>
                    <input
                      id="reg-email"
                      type="email"
                      value={regEmail}
                      onChange={(e) => setRegEmail(e.target.value)}
                      placeholder="jordan@example.com"
                    />
                  </div>

                  {error && (
                    <div className="alert alert-error" role="alert">
                      {error}
                    </div>
                  )}

                  <button
                    className="btn btn-primary btn-block"
                    type="submit"
                    style={{ background: "#059669", borderColor: "#059669" }}
                    disabled={loading}
                  >
                    {loading ? <span className="spinner" /> : "Complete Registration"}
                  </button>
                </form>
              </>
            )}

            <div style={{ marginTop: "1rem", textAlign: "center", fontSize: "0.78rem", color: "var(--muted)" }}>
              🔒 Your personal health information is private and encrypted.
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
