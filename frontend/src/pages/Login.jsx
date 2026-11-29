import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { Field, Notice } from "../components/ui.jsx";
import { PasswordInput } from "../components/Forms.jsx";
import { SITE } from "../config.js";
import { useAuth } from "../lib/auth.jsx";
import { usePageTitle } from "../lib/usePageTitle.js";

export default function Login() {
  usePageTitle("Sign in");
  const { user, signIn, notice, clearNotice } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [admin, setAdmin] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to="/app" replace />;

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const me = await signIn(email.trim(), password, admin);
      const from = location.state && location.state.from && location.state.from.pathname;
      navigate(from && from.startsWith("/app") ? from : me.role === "admin" ? "/app/admin/overview" : "/app", { replace: true });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="container page">
      <div className="narrow">
        <h1>Sign in</h1>
        <div className="btn-row" role="group" aria-label="Account type" style={{ marginBottom: 16 }}>
          <button type="button" className={"btn btn-small " + (admin ? "btn-quiet" : "")} aria-pressed={!admin} onClick={() => setAdmin(false)}>
            User
          </button>
          <button type="button" className={"btn btn-small " + (admin ? "" : "btn-quiet")} aria-pressed={admin} onClick={() => setAdmin(true)}>
            Administrator
          </button>
        </div>
        {notice ? <Notice kind="warn">{notice}</Notice> : null}
        {error ? <Notice kind="error">{error}</Notice> : null}
        <form onSubmit={submit} onChange={clearNotice}>
          <Field id="email" label="Email">
            <input id="email" type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </Field>
          <Field id="password" label="Password">
            <PasswordInput id="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
          </Field>
          <button type="submit" className="btn" disabled={busy}>
            {busy ? "Signing in" : admin ? "Sign in as administrator" : "Sign in"}
          </button>
        </form>
        {admin ? (
          <p className="hint" style={{ marginTop: 14 }}>
            Administrator accounts are set up by the people who run the service. They cannot be created here.
          </p>
        ) : (
          <p style={{ marginTop: 14 }}>
            No account yet? <Link to="/register">Create one</Link>.
          </p>
        )}
        <p className="hint">
          Forgot your password? Write to <a href={`mailto:${SITE.contactEmail}`}>{SITE.contactEmail}</a>.
        </p>
      </div>
    </div>
  );
}
