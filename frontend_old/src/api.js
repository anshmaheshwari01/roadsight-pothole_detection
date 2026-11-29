// Where the backend runs. Change it here if you start the backend on another address or port.
export const API = import.meta.env.VITE_API || "http://127.0.0.1:8000";

async function request(path, options) {
  const r = await fetch(API + path, options);
  if (!r.ok) throw new Error(`${path} answered ${r.status}`);
  return r.json();
}

export const getReports = (status) =>
  request("/reports?limit=500" + (status ? `&status=${encodeURIComponent(status)}` : ""));

export const getStats = () => request("/stats");

export const updateReport = (id, status, notes) =>
  request(`/reports/${id}/status`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status, notes }),
  });
