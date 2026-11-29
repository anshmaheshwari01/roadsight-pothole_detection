import { useState } from "react";
import { Notice, Field } from "../components/ui.jsx";
import { api } from "../lib/api.js";
import { SITE } from "../config.js";
import { usePageTitle } from "../lib/usePageTitle.js";

export default function Contact() {
  usePageTitle("Contact us");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [message, setMessage] = useState("");
  const [website, setWebsite] = useState(""); // honeypot: hidden from people, bots fill it in
  const [status, setStatus] = useState({ kind: "", text: "" });
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    if (message.trim().length < 10) return setStatus({ kind: "error", text: "Please write at least 10 characters." });
    setBusy(true);
    setStatus({ kind: "", text: "" });
    try {
      await api("/contact", { method: "POST", json: { name, email, message, website } });
      setStatus({ kind: "ok", text: "Thank you. Your message has been sent." });
      setName("");
      setEmail("");
      setMessage("");
    } catch (err) {
      setStatus({ kind: "error", text: err.message });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="container page">
      <div className="narrow">
        <h1>Contact us</h1>
        <p>Questions about RoadSight Pothole Detection? Write to us, or email <a href={`mailto:${SITE.contactEmail}`}>{SITE.contactEmail}</a>.</p>
        {status.kind ? <Notice kind={status.kind}>{status.text}</Notice> : null}
        <form onSubmit={submit}>
          <Field id="contact-name" label="Name">
            <input id="contact-name" type="text" maxLength={80} value={name} onChange={(e) => setName(e.target.value)} />
          </Field>
          <Field id="contact-email" label="Email">
            <input id="contact-email" type="email" required maxLength={254} value={email} onChange={(e) => setEmail(e.target.value)} />
          </Field>
          <Field id="contact-message" label="Message" hint="At least 10 characters.">
            <textarea id="contact-message" required rows={6} maxLength={2000} value={message} onChange={(e) => setMessage(e.target.value)} />
          </Field>
          <div className="honeypot" aria-hidden="true">
            <label htmlFor="contact-website">Leave this empty</label>
            <input id="contact-website" type="text" tabIndex={-1} autoComplete="off" value={website} onChange={(e) => setWebsite(e.target.value)} />
          </div>
          <button type="submit" className="btn" disabled={busy}>
            {busy ? "Sending" : "Send message"}
          </button>
        </form>
      </div>
    </div>
  );
}
