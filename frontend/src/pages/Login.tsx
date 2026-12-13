import PhoneInput from "../components/PhoneInput";
import { useEffect, useState, type FormEvent } from "react";
import { api, type AuthResponse, type OtpChallenge, type PatientProfile } from "../api";
import { useAuth } from "../auth";
import Header from "../components/Header";

const EMPTY_PROFILE = {
  date_of_birth: "",
  age: "",
  gender: "",
  phone: "",
  address: "",
  occupation: "",
  marital_status: "",
  blood_group: "",
  allergies: "",
  medical_conditions: "",
  emergency_contact_name: "",
  emergency_contact_phone: "",
};

export function ageFromDob(dob: string): number {
  const d = new Date(dob + "T00:00:00");
  const t = new Date();
  let age = t.getFullYear() - d.getFullYear();
  if (t.getMonth() < d.getMonth() || (t.getMonth() === d.getMonth() && t.getDate() < d.getDate())) age--;
  return age;
}

type PortalType = "admin" | "patient";
type PatientMode = "signin" | "register";
type ViewMode = "login" | "forgot";

export default function Login() {
  const { login } = useAuth();
  const [viewMode, setViewMode] = useState<ViewMode>("login");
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
  const [regProfile, setRegProfile] = useState(EMPTY_PROFILE);
  const setProfileField = (k: keyof typeof EMPTY_PROFILE, v: string) =>
    setRegProfile((p) => ({ ...p, [k]: v }));

  // Forgot Password fields & state
  const [forgotIdentifier, setForgotIdentifier] = useState("");
  const [forgotStep, setForgotStep] = useState<1 | 2>(1);
  const [recoveryCode, setRecoveryCode] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [maskedEmail, setMaskedEmail] = useState("");
  const [demoCode, setDemoCode] = useState("");
  const [forgotError, setForgotError] = useState("");
  const [forgotSuccessMsg, setForgotSuccessMsg] = useState("");
  const [forgotLoading, setForgotLoading] = useState(false);

  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  // E-mail one-time code (second step of sign-in and of patient registration)
  const [otp, setOtp] = useState<(OtpChallenge & { kind: "login" | "register" }) | null>(null);
  const [otpCode, setOtpCode] = useState("");
  const [otpSecondsLeft, setOtpSecondsLeft] = useState(0);
  const [otpResendIn, setOtpResendIn] = useState(0);

  useEffect(() => {
    if (!otp) return;
    const t = setInterval(() => {
      setOtpSecondsLeft((n) => Math.max(0, n - 1));
      setOtpResendIn((n) => Math.max(0, n - 1));
    }, 1000);
    return () => clearInterval(t);
  }, [otp?.challenge_id]);

  /** Either finish signing in, or switch to the "enter your code" step. */
  function handleAuthResult(res: AuthResponse | OtpChallenge, kind: "login" | "register") {
    if ("otp_required" in res) {
      setOtp({ ...res, kind });
      setOtpCode("");
      setOtpSecondsLeft(res.expires_in);
      setOtpResendIn(res.resend_in);
    } else {
      login(res.token, res.username, res.name, res.role);
    }
  }

  async function handleVerifyOtp(e: FormEvent) {
    e.preventDefault();
    if (!otp) return;
    setError("");
    setLoading(true);
    try {
      const res = otp.kind === "register"
        ? await api.verifyRegisterOtp(otp.challenge_id, otpCode)
        : await api.verifyLoginOtp(otp.challenge_id, otpCode);
      login(res.token, res.username, res.name, res.role);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Verification failed.");
    } finally {
      setLoading(false);
    }
  }

  async function handleResendOtp() {
    if (!otp || otpResendIn > 0) return;
    setError("");
    try {
      const res = otp.kind === "register"
        ? await api.resendRegisterOtp(otp.challenge_id)
        : await api.resendLoginOtp(otp.challenge_id);
      setOtp({ ...res, kind: otp.kind });
      setOtpCode("");
      setOtpSecondsLeft(res.expires_in);
      setOtpResendIn(res.resend_in);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not resend the code.");
    }
  }

  function cancelOtp() {
    setOtp(null);
    setOtpCode("");
    setError("");
  }

  // Clinical / Admin Login
  async function handleAdminLogin(e: FormEvent) {
    e.preventDefault();
    setError("");
    setForgotSuccessMsg("");
    setLoading(true);
    try {
      handleAuthResult(await api.login(adminUser, adminPass, "admin"), "login");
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
    setForgotSuccessMsg("");
    setLoading(true);
    try {
      handleAuthResult(await api.login(patientUser, patientPass, "patient"), "login");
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
    setForgotSuccessMsg("");
    setLoading(true);
    try {
      const profile: PatientProfile = {};
      for (const [k, v] of Object.entries(regProfile)) {
        if (String(v).trim()) (profile as Record<string, string | number>)[k] = k === "age" ? Number(v) : String(v).trim();
      }
      if (profile.age === undefined && !profile.date_of_birth) {
        setError("Please enter your date of birth or age.");
        return;
      }
      const res = await api.register({
        name: regName,
        username: regUser,
        password: regPass,
        role: "patient",
        email: regEmail,
        profile,
      });
      handleAuthResult(res, "register");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Registration failed.");
    } finally {
      setLoading(false);
    }
  }

  // 1-Click quick login
  async function quickLogin(u: string, p: string, targetPortal: PortalType) {
    setError("");
    setForgotSuccessMsg("");
    setLoading(true);
    try {
      handleAuthResult(await api.login(u, p, targetPortal), "login");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign-in failed.");
    } finally {
      setLoading(false);
    }
  }

  // Step 1: Request Password Recovery Code
  async function handleRequestRecoveryCode(e: FormEvent) {
    e.preventDefault();
    setForgotError("");
    setForgotLoading(true);
    try {
      const res = await api.forgotPassword(forgotIdentifier.trim());
      setMaskedEmail(res.masked_email || "your registered email");
      setDemoCode(res.code || "");
      setRecoveryCode(res.code || "");
      setForgotStep(2);
    } catch (err) {
      setForgotError(err instanceof Error ? err.message : "Account lookup failed. Please check your username or email.");
    } finally {
      setForgotLoading(false);
    }
  }

  // Step 2: Confirm Code and Reset Password
  async function handleConfirmResetPassword(e: FormEvent) {
    e.preventDefault();
    setForgotError("");
    if (newPassword.length < 6) {
      setForgotError("New password must be at least 6 characters.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setForgotError("Passwords do not match. Please re-type your new password.");
      return;
    }

    setForgotLoading(true);
    try {
      const res = await api.resetPassword(forgotIdentifier.trim(), recoveryCode.trim(), newPassword);
      setForgotSuccessMsg(res.message || "Password successfully reset! Please log in.");
      // Pre-populate username on sign in
      if (portal === "admin") {
        setAdminUser(forgotIdentifier.trim());
        setAdminPass("");
      } else {
        setPatientUser(forgotIdentifier.trim());
        setPatientPass("");
      }
      // Return to login screen
      setViewMode("login");
      setForgotStep(1);
      setForgotIdentifier("");
      setRecoveryCode("");
      setNewPassword("");
      setConfirmPassword("");
    } catch (err) {
      setForgotError(err instanceof Error ? err.message : "Password reset failed. Invalid or expired code.");
    } finally {
      setForgotLoading(false);
    }
  }

  return (
    <div className="login-wrap">
      <div className="login-card" style={{ maxWidth: "480px" }}>
        <Header
          title="Therapy Notes & Care Portal"
          subtitle="Enterprise Health Records & Client Care Gateway"
        />

        {forgotSuccessMsg && viewMode === "login" && (
          <div
            className="alert"
            style={{
              marginBottom: "1rem",
              background: "#dcfce7",
              borderColor: "#86efac",
              color: "#166534",
              fontWeight: 600,
            }}
          >
            ✅ {forgotSuccessMsg}
          </div>
        )}

        {/* ════════════════════════════════════════════════════════════════════════════
            FORGOT PASSWORD / PASSWORD RESET CARD
           ════════════════════════════════════════════════════════════════════════════ */}
        {otp ? (
          <div className="card" style={{ borderTop: "4px solid var(--primary)" }}>
            <span className="eyebrow">Two-step verification</span>
            <h3 style={{ margin: "0.25rem 0 0.5rem 0" }}>Enter your verification code</h3>
            <p className="muted" style={{ fontSize: "0.88rem", marginBottom: "1rem" }}>
              We emailed a 6-digit code to <strong>{otp.masked_email}</strong>.{" "}
              {otpSecondsLeft > 0
                ? `It expires in ${Math.floor(otpSecondsLeft / 60)}:${String(otpSecondsLeft % 60).padStart(2, "0")}.`
                : "This code has expired - request a new one."}
            </p>
            {otp.code && (
              <div className="alert" style={{ marginBottom: "1rem" }}>Demo mode - your code is <strong>{otp.code}</strong></div>
            )}
            {error && (
              <div className="alert alert-error" role="alert" style={{ marginBottom: "1rem" }}>⚠️ {error}</div>
            )}
            <form onSubmit={handleVerifyOtp}>
              <div className="field">
                <label htmlFor="otp-code">Verification code</label>
                <input
                  id="otp-code"
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  maxLength={6}
                  pattern="[0-9]{6}"
                  value={otpCode}
                  onChange={(e) => setOtpCode(e.target.value.replace(/\D/g, ""))}
                  placeholder="000000"
                  style={{ letterSpacing: "0.4em", fontSize: "1.3rem", textAlign: "center" }}
                  autoFocus
                  required
                />
              </div>
              <button className="btn" type="submit" disabled={loading || otpCode.length !== 6}>
                {loading ? "Verifying..." : otp.kind === "register" ? "Verify & create account" : "Verify & sign in"}
              </button>
            </form>
            <div style={{ display: "flex", justifyContent: "space-between", marginTop: "1rem", fontSize: "0.88rem" }}>
              <button type="button" className="btn btn-secondary" onClick={handleResendOtp} disabled={otpResendIn > 0}>
                {otpResendIn > 0 ? `Resend code in ${otpResendIn}s` : "Resend code"}
              </button>
              <button type="button" className="btn btn-secondary" onClick={cancelOtp}>Back</button>
            </div>
          </div>
        ) : viewMode === "forgot" ? (
          <div className="card" style={{ borderTop: "4px solid #0284c7" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.5rem" }}>
              <span className="eyebrow" style={{ color: "#0284c7" }}>Security & Recovery</span>
              <span className="role-badge" style={{ background: "#e0f2fe", color: "#0369a1" }}>🔐 Self-Service Reset</span>
            </div>

            <h3 style={{ margin: "0.25rem 0 0.5rem 0" }}>Reset Your Password</h3>
            <p className="muted" style={{ fontSize: "0.88rem", marginBottom: "1.25rem" }}>
              {forgotStep === 1
                ? "Enter your account username or registered email address to receive a 6-digit verification code."
                : `Enter the 6-digit recovery code sent to ${maskedEmail} and choose your new password.`}
            </p>

            {forgotError && (
              <div className="alert alert-error" role="alert" style={{ marginBottom: "1rem" }}>
                ⚠️ {forgotError}
              </div>
            )}

            {/* STEP 1: Enter Username / Email */}
            {forgotStep === 1 && (
              <form onSubmit={handleRequestRecoveryCode}>
                <div className="field">
                  <label htmlFor="forgot-ident">Username or Registered Email</label>
                  <input
                    id="forgot-ident"
                    type="text"
                    value={forgotIdentifier}
                    onChange={(e) => setForgotIdentifier(e.target.value)}
                    placeholder="e.g. patient_alex, admin, or alex.j@example.com"
                    required
                    autoFocus
                  />
                </div>

                <button className="btn btn-primary btn-block" type="submit" disabled={forgotLoading} style={{ marginTop: "0.5rem" }}>
                  {forgotLoading ? <span className="spinner" /> : "Request Recovery Code →"}
                </button>
              </form>
            )}

            {/* STEP 2: Enter Code and New Password */}
            {forgotStep === 2 && (
              <form onSubmit={handleConfirmResetPassword}>
                {demoCode && (
                  <div
                    style={{
                      background: "#f0fdf4",
                      border: "1px dashed #22c55e",
                      borderRadius: "8px",
                      padding: "0.6rem 0.8rem",
                      marginBottom: "1rem",
                      fontSize: "0.85rem",
                      color: "#15803d",
                    }}
                  >
                    <strong>📩 Verification Code Generated:</strong>
                    <div style={{ marginTop: "0.2rem", display: "flex", alignItems: "center", justifyContent: "space-between" }}>
                      <span>Code dispatched to <em>{maskedEmail}</em></span>
                      <span
                        style={{
                          background: "#dcfce7",
                          padding: "0.2rem 0.6rem",
                          borderRadius: "4px",
                          fontWeight: 700,
                          letterSpacing: "1px",
                          color: "#166534",
                        }}
                      >
                        {demoCode}
                      </span>
                    </div>
                  </div>
                )}

                <div className="field">
                  <label htmlFor="recovery-code">6-Digit Verification Code</label>
                  <input
                    id="recovery-code"
                    type="text"
                    maxLength={6}
                    value={recoveryCode}
                    onChange={(e) => setRecoveryCode(e.target.value)}
                    placeholder="e.g. 123456"
                    required
                  />
                </div>

                <div className="field">
                  <label htmlFor="new-pass">New Password</label>
                  <input
                    id="new-pass"
                    type="password"
                    autoComplete="new-password"
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    placeholder="Minimum 6 characters"
                    required
                  />
                </div>

                <div className="field">
                  <label htmlFor="confirm-pass">Confirm New Password</label>
                  <input
                    id="confirm-pass"
                    type="password"
                    autoComplete="new-password"
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    placeholder="Re-enter new password"
                    required
                  />
                </div>

                <button
                  className="btn btn-primary btn-block"
                  type="submit"
                  disabled={forgotLoading}
                  style={{ background: "#059669", borderColor: "#059669", marginTop: "0.5rem" }}
                >
                  {forgotLoading ? <span className="spinner" /> : "Save New Password & Unlock Account"}
                </button>
              </form>
            )}

            <div style={{ marginTop: "1.25rem", textAlign: "center" }}>
              <button
                type="button"
                onClick={() => {
                  setViewMode("login");
                  setForgotError("");
                  setForgotStep(1);
                }}
                style={{
                  background: "none",
                  border: "none",
                  color: "var(--muted)",
                  fontSize: "0.85rem",
                  cursor: "pointer",
                  fontWeight: 600,
                  textDecoration: "underline",
                }}
              >
                ← Return to Sign In
              </button>
            </div>
          </div>
        ) : (
          /* ════════════════════════════════════════════════════════════════════════════
             STANDARD LOGIN CARD (Portal Selector + Patient / Admin Forms)
             ════════════════════════════════════════════════════════════════════════════ */
          <>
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

                  <div className="field" style={{ marginBottom: "0.35rem" }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <label htmlFor="admin-pass" style={{ marginBottom: 0 }}>Password</label>
                      <button
                        type="button"
                        onClick={() => {
                          setForgotIdentifier(adminUser || "");
                          setViewMode("forgot");
                          setForgotStep(1);
                          setError("");
                          setForgotError("");
                        }}
                        style={{
                          background: "none",
                          border: "none",
                          color: "var(--primary)",
                          fontSize: "0.82rem",
                          fontWeight: 600,
                          cursor: "pointer",
                          padding: 0,
                          textDecoration: "underline",
                        }}
                      >
                        Forgot Password?
                      </button>
                    </div>
                    <input
                      id="admin-pass"
                      type="password"
                      autoComplete="current-password"
                      value={adminPass}
                      onChange={(e) => setAdminPass(e.target.value)}
                      placeholder="Enter staff password"
                      required
                      style={{ marginTop: "0.35rem" }}
                    />
                  </div>

                  {error && (
                    <div className="alert alert-error" role="alert" style={{ marginTop: "0.75rem" }}>
                      {error}
                    </div>
                  )}

                  <button className="btn btn-primary btn-block" type="submit" disabled={loading} style={{ marginTop: "0.75rem" }}>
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

                      <div className="field" style={{ marginBottom: "0.35rem" }}>
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                          <label htmlFor="patient-pass" style={{ marginBottom: 0 }}>Password</label>
                          <button
                            type="button"
                            onClick={() => {
                              setForgotIdentifier(patientUser || "");
                              setViewMode("forgot");
                              setForgotStep(1);
                              setError("");
                              setForgotError("");
                            }}
                            style={{
                              background: "none",
                              border: "none",
                              color: "#059669",
                              fontSize: "0.82rem",
                              fontWeight: 600,
                              cursor: "pointer",
                              padding: 0,
                              textDecoration: "underline",
                            }}
                          >
                            Forgot Password?
                          </button>
                        </div>
                        <input
                          id="patient-pass"
                          type="password"
                          autoComplete="current-password"
                          value={patientPass}
                          onChange={(e) => setPatientPass(e.target.value)}
                          placeholder="Enter password"
                          required
                          style={{ marginTop: "0.35rem" }}
                        />
                      </div>

                      {error && (
                        <div className="alert alert-error" role="alert" style={{ marginTop: "0.75rem" }}>
                          {error}
                        </div>
                      )}

                      <button
                        className="btn btn-primary btn-block"
                        type="submit"
                        style={{ background: "#059669", borderColor: "#059669", marginTop: "0.75rem" }}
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

                      <h4 style={{ margin: "1.1rem 0 0.4rem" }}>Personal details</h4>
                      <div className="reg-grid">
                        <div className="field">
                          <label htmlFor="reg-dob">Date of Birth</label>
                          <input
                            id="reg-dob"
                            type="date"
                            max={new Date().toISOString().slice(0, 10)}
                            value={regProfile.date_of_birth}
                            onChange={(e) => {
                              const dob = e.target.value;
                              setProfileField("date_of_birth", dob);
                              if (dob) setProfileField("age", String(ageFromDob(dob)));
                            }}
                          />
                        </div>
                        <div className="field">
                          <label htmlFor="reg-age">Age *</label>
                          <input
                            id="reg-age"
                            type="number"
                            min={0}
                            max={120}
                            value={regProfile.age}
                            onChange={(e) => setProfileField("age", e.target.value)}
                            readOnly={!!regProfile.date_of_birth}
                            title={regProfile.date_of_birth ? "Calculated from date of birth" : undefined}
                            placeholder="Years"
                            required
                          />
                        </div>
                        <div className="field">
                          <label htmlFor="reg-gender">Gender *</label>
                          <select
                            id="reg-gender"
                            value={regProfile.gender}
                            onChange={(e) => setProfileField("gender", e.target.value)}
                            required
                          >
                            <option value="">Select…</option>
                            <option>Female</option>
                            <option>Male</option>
                            <option>Non-binary</option>
                            <option>Other</option>
                            <option value="prefer not to say">Prefer not to say</option>
                          </select>
                        </div>
                        <div className="field">
                          <label htmlFor="reg-phone">Phone *</label>
                          <PhoneInput
                            id="reg-phone"
                            value={regProfile.phone}
                            onChange={(v) => setProfileField("phone", v)}
                            required
                          />
                        </div>
                        <div className="field">
                          <label htmlFor="reg-occupation">Occupation</label>
                          <input
                            id="reg-occupation"
                            type="text"
                            value={regProfile.occupation}
                            onChange={(e) => setProfileField("occupation", e.target.value)}
                            placeholder="e.g. Teacher"
                          />
                        </div>
                        <div className="field">
                          <label htmlFor="reg-marital">Marital Status</label>
                          <select
                            id="reg-marital"
                            value={regProfile.marital_status}
                            onChange={(e) => setProfileField("marital_status", e.target.value)}
                          >
                            <option value="">Select…</option>
                            <option>Single</option>
                            <option>Married</option>
                            <option>Divorced</option>
                            <option>Widowed</option>
                            <option>Separated</option>
                          </select>
                        </div>
                      </div>
                      <div className="field">
                        <label htmlFor="reg-address">Address</label>
                        <input
                          id="reg-address"
                          type="text"
                          autoComplete="street-address"
                          value={regProfile.address}
                          onChange={(e) => setProfileField("address", e.target.value)}
                          placeholder="Street, city"
                        />
                      </div>

                      <h4 style={{ margin: "1.1rem 0 0.4rem" }}>Medical details (optional)</h4>
                      <div className="reg-grid">
                        <div className="field">
                          <label htmlFor="reg-blood">Blood Group</label>
                          <select
                            id="reg-blood"
                            value={regProfile.blood_group}
                            onChange={(e) => setProfileField("blood_group", e.target.value)}
                          >
                            <option value="">Select…</option>
                            {["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"].map((b) => (
                              <option key={b}>{b}</option>
                            ))}
                          </select>
                        </div>
                        <div className="field">
                          <label htmlFor="reg-allergies">Allergies</label>
                          <input
                            id="reg-allergies"
                            type="text"
                            value={regProfile.allergies}
                            onChange={(e) => setProfileField("allergies", e.target.value)}
                            placeholder="e.g. Penicillin"
                          />
                        </div>
                      </div>
                      <div className="field">
                        <label htmlFor="reg-conditions">Existing Medical Conditions</label>
                        <input
                          id="reg-conditions"
                          type="text"
                          value={regProfile.medical_conditions}
                          onChange={(e) => setProfileField("medical_conditions", e.target.value)}
                          placeholder="e.g. Asthma, hypertension"
                        />
                      </div>
                      <div className="reg-grid">
                        <div className="field">
                          <label htmlFor="reg-em-name">Emergency Contact</label>
                          <input
                            id="reg-em-name"
                            type="text"
                            value={regProfile.emergency_contact_name}
                            onChange={(e) => setProfileField("emergency_contact_name", e.target.value)}
                            placeholder="Name & relation"
                          />
                        </div>
                        <div className="field">
                          <label htmlFor="reg-em-phone">Emergency Phone</label>
                          <PhoneInput
                            id="reg-em-phone"
                            value={regProfile.emergency_contact_phone}
                            onChange={(v) => setProfileField("emergency_contact_phone", v)}
                          />
                        </div>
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
          </>
        )}
      </div>
    </div>
  );
}
