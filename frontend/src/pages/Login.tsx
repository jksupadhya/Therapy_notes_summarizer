import { useState, type FormEvent } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import Header from "../components/Header";

export default function Login() {
  const { login } = useAuth();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const res = await api.login(username, password);
      login(res.token, res.username);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign-in failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="login-wrap">
      <div className="login-card">
        <Header title="Therapy Notes Summarizer" subtitle="Secure sign-in for clinical staff" />
        <div className="card">
          <span className="eyebrow">Sign in</span>
          <h3>Welcome back</h3>
          <p className="muted" style={{ marginBottom: "1rem" }}>
            Enter your credentials to access the dashboard.
          </p>

          <form onSubmit={onSubmit}>
            <div className="field">
              <label htmlFor="username">Username</label>
              <input
                id="username"
                type="text"
                autoComplete="username"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                required
              />
            </div>
            <div className="field">
              <label htmlFor="password">Password</label>
              <input
                id="password"
                type="password"
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
              />
            </div>

            {error && (
              <div className="alert alert-error" role="alert">
                {error}
              </div>
            )}

            <button className="btn btn-primary btn-block" type="submit" disabled={loading}>
              {loading ? <span className="spinner" /> : "Sign in"}
            </button>
          </form>

          <p className="muted" style={{ fontSize: "0.85rem", marginTop: "0.75rem" }}>
            Credentials come from <code>APP_USERNAME</code> / <code>APP_PASSWORD</code> in the backend{" "}
            <code>.env</code>.
          </p>
        </div>
      </div>
    </div>
  );
}
