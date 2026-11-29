// All calls to the backend go through api(). Addresses are relative: the page and the API share one origin
// (the backend serves the built site; in development Vite forwards the calls).
export const API = import.meta.env.VITE_API || "";
const TOKEN_KEY = "roadsight.token";

export const getToken = () => {
  try { return localStorage.getItem(TOKEN_KEY); } catch { return null; }
};
export const setToken = (t) => {
  try { if (t) localStorage.setItem(TOKEN_KEY, t); else localStorage.removeItem(TOKEN_KEY); } catch { /* storage blocked */ }
};

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

function messageOf(body, status) {
  const d = body && body.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d) && d.length) return d.map((x) => x.msg).join("; ");
  return `Request failed (${status}).`;
}

export async function api(path, { method = "GET", json, form, signal, raw = false } = {}) {
  const headers = { "ngrok-skip-browser-warning": "true" };   // lets requests through ngrok's free-plan warning page
  const token = getToken();
  if (token) headers.Authorization = "Bearer " + token;
  let body;
  if (json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(json);
  } else if (form) {
    body = form;
  }
  let res;
  try {
    res = await fetch(API + path, { method, headers, body, signal });
  } catch (e) {
    if (e && e.name === "AbortError") throw e;
    throw new ApiError("Cannot reach the server. Check your connection and try again.", 0);
  }
  if (res.status === 401 && token) window.dispatchEvent(new Event("roadsight:signed-out"));
  if (!res.ok) {
    let b = null;
    try { b = await res.json(); } catch { /* not JSON */ }
    throw new ApiError(messageOf(b, res.status), res.status);
  }
  if (raw) return res;
  if (res.status === 204) return null;
  return res.json();
}

export const absolute = (path) => API + path;
export const withQuery = (url, params) => url + (url.includes("?") ? "&" : "?") + params;

// For pictures that need the Authorization header (they cannot be plain <img src> links).
export async function fetchBlobUrl(path, signal) {
  const res = await api(path, { raw: true, signal });
  return URL.createObjectURL(await res.blob());
}

export async function downloadFile(path, filename) {
  const res = await api(path, { raw: true });
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
}
