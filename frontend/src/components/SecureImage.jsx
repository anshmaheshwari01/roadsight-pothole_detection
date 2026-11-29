import { useEffect, useState } from "react";
import { fetchBlobUrl } from "../lib/api.js";

// Shows a picture that needs the login token. A plain <img src> cannot send the token, so the picture
// is downloaded through the API and shown from a temporary local address.
export default function SecureImage({ path, alt, className, loading }) {
  const [src, setSrc] = useState(null);

  useEffect(() => {
    if (!path) return undefined;
    let alive = true;
    let made = null;
    const ctrl = new AbortController();
    fetchBlobUrl(path, ctrl.signal)
      .then((u) => {
        made = u;
        if (alive) setSrc(u);
        else URL.revokeObjectURL(u);
      })
      .catch(() => {});
    return () => {
      alive = false;
      ctrl.abort();
      if (made) URL.revokeObjectURL(made);
    };
  }, [path]);

  if (!src) {
    return (
      <span
        role="img"
        aria-label={alt}
        className={className}
        style={{ display: "inline-block", minWidth: 60, minHeight: 40, background: "var(--line)" }}
      />
    );
  }
  return <img src={src} alt={alt} className={className} loading={loading} />;
}
