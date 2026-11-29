// Cookie and tracking consent. Stored in this browser only. Nothing non-essential runs before "accept".
const KEY = "roadsight.consent";

export const getConsent = () => {
  try {
    const v = localStorage.getItem(KEY);
    return v === "accepted" || v === "rejected" ? v : null;
  } catch {
    return null;
  }
};

export const setConsent = (value) => {
  try {
    localStorage.setItem(KEY, value);
  } catch {
    /* storage blocked: the banner simply shows again */
  }
  window.dispatchEvent(new Event("roadsight:consent"));
};

// Loads a third-party script only after "accept". Set the script address in frontend/.env:
//   VITE_ANALYTICS_SRC=https://...   (for example Plausible or GA4)
//   VITE_REPLAY_SRC=https://...      (session replay; leave empty to keep replay off)
// Loaded at most once per page visit.
let loaded = false;
export function loadConsentedScripts() {
  if (loaded || getConsent() !== "accepted") return;
  loaded = true;
  for (const src of [import.meta.env.VITE_ANALYTICS_SRC, import.meta.env.VITE_REPLAY_SRC]) {
    if (!src) continue;
    const s = document.createElement("script");
    s.src = src;
    s.async = true;
    s.defer = true;
    document.head.appendChild(s);
  }
}

// Adds UTM campaign values from the address to localStorage, so a sign-up can be traced to its source.
export function captureUtm() {
  try {
    const p = new URLSearchParams(window.location.search);
    const found = {};
    for (const k of ["utm_source", "utm_medium", "utm_campaign"]) {
      const v = p.get(k);
      if (v) found[k] = v.slice(0, 80);
    }
    if (Object.keys(found).length) localStorage.setItem("roadsight.utm", JSON.stringify(found));
  } catch {
    /* ignore */
  }
}
