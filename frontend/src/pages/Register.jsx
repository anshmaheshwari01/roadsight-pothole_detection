import { useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { Field, Notice } from "../components/ui.jsx";
import { PasswordInput } from "../components/Forms.jsx";
import { useAuth } from "../lib/auth.jsx";
import { usePageTitle } from "../lib/usePageTitle.js";

// Whole years between the date of birth (YYYY-MM-DD) and today. Null if the date is not valid.
function ageOn(isoDate) {
  const dob = new Date(isoDate + "T00:00:00");
  if (Number.isNaN(dob.getTime()) || dob > new Date()) return null;
  const today = new Date();
  let years = today.getFullYear() - dob.getFullYear();
  const beforeBirthday =
    today.getMonth() < dob.getMonth() || (today.getMonth() === dob.getMonth() && today.getDate() < dob.getDate());
  if (beforeBirthday) years -= 1;
  return years;
}

export default function Register() {
  usePageTitle("Create an account");
  const { user, register } = useAuth();
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [again, setAgain] = useState("");
  const [dateOfBirth, setDateOfBirth] = useState("");
  const [parentEmail, setParentEmail] = useState("");
  const [parentConsent, setParentConsent] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to="/app" replace />;

  const age = dateOfBirth ? ageOn(dateOfBirth) : null;
  const needsParent = age !== null && age >= 15 && age < 18;

  async function submit(e) {
    e.preventDefault();
    setError("");
    if (password.length < 8) return setError("The password must have at least 8 characters.");
    if (password !== again) return setError("The two passwords are different.");
    if (!dateOfBirth) return setError("Enter your date of birth.");
    if (age === null || age < 15) return setError("You must be at least 15 years old to create an account.");
    if (needsParent && !parentEmail.trim()) return setError("Users aged 15 to 17 need a parent or guardian email address.");
    if (needsParent && !parentConsent) return setError("A parent or guardian must agree before you can sign up.");
    setBusy(true);
    try {
      await register({
        name: name.trim(),
        email: email.trim(),
        password,
        dateOfBirth,
        parentEmail: needsParent ? parentEmail.trim() : null,
        parentConsent: needsParent ? parentConsent : false,
      });
      navigate("/app", { replace: true });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="container page">
      <div className="narrow">
        <h1>Create an account</h1>
        {error ? <Notice kind="error">{error}</Notice> : null}
        <form onSubmit={submit}>
          <Field id="name" label="Name (optional)">
            <input id="name" type="text" autoComplete="name" maxLength={60} value={name} onChange={(e) => setName(e.target.value)} />
          </Field>
          <Field id="email" label="Email">
            <input id="email" type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </Field>
          <Field id="password" label="Password" hint="At least 8 characters.">
            <PasswordInput id="password" autoComplete="new-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
          </Field>
          <Field id="again" label="Password again">
            <PasswordInput id="again" autoComplete="new-password" required value={again} onChange={(e) => setAgain(e.target.value)} />
          </Field>
          <Field id="dob" label="Date of birth" hint="You must be at least 15 years old to create an account.">
            <input id="dob" type="date" required value={dateOfBirth} onChange={(e) => setDateOfBirth(e.target.value)} />
          </Field>
          {needsParent ? (
            <div className="parent-consent">
              <p className="hint">Users aged 15 to 17 need a parent or guardian to agree.</p>
              <Field id="parent-email" label="Parent or guardian email">
                <input id="parent-email" type="email" required value={parentEmail} onChange={(e) => setParentEmail(e.target.value)} />
              </Field>
              <label className="checkbox">
                <input type="checkbox" checked={parentConsent} onChange={(e) => setParentConsent(e.target.checked)} required />
                My parent or guardian has read the privacy policy and agrees that I may use RoadSight Pothole Detection.
              </label>
            </div>
          ) : null}
          <p className="hint">
            By creating an account you agree to the <Link to="/terms">terms and conditions</Link> and accept the{" "}
            <Link to="/privacy">privacy policy</Link>.
          </p>
          <button type="submit" className="btn" disabled={busy}>
            {busy ? "Creating the account" : "Create the account"}
          </button>
        </form>
        <p style={{ marginTop: 14 }}>
          Already have an account? <Link to="/login">Sign in</Link>.
        </p>
      </div>
    </div>
  );
}
