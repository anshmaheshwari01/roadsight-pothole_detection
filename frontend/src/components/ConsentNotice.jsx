import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { getConsent, setConsent } from "../lib/consent.js";

export default function ConsentNotice() {
  const [choice, setChoice] = useState(getConsent());

  useEffect(() => {
    const sync = () => setChoice(getConsent());
    window.addEventListener("roadsight:consent", sync);
    return () => window.removeEventListener("roadsight:consent", sync);
  }, []);

  if (choice) return null;

  return (
    <div className="cookie-banner" role="region" aria-label="Cookie consent">
      <p>
        We use only essential storage to keep you signed in. With your permission we also use analytics and session replay to
        improve the site. See our <Link to="/privacy">privacy policy</Link>.
      </p>
      <div className="btn-row">
        <button type="button" className="btn btn-small" onClick={() => setConsent("accepted")}>
          Accept
        </button>
        <button type="button" className="btn btn-small btn-quiet" onClick={() => setConsent("rejected")}>
          Reject
        </button>
      </div>
    </div>
  );
}
