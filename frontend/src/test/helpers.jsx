import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { vi } from "vitest";
import App from "../App.jsx";
import { AuthProvider } from "../lib/auth.jsx";

export const json = (body, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

// routes: { "GET /reports": body | (opts) => Response-or-body }. Returns the list of calls made.
export function mockApi(routes) {
  const calls = [];
  globalThis.fetch = vi.fn(async (url, opts = {}) => {
    const method = (opts.method || "GET").toUpperCase();
    const path = String(url).split("?")[0];
    calls.push({ method, path, url: String(url), body: opts.body });
    const h = routes[`${method} ${path}`];
    if (h === undefined) return json({ detail: `no mock for ${method} ${path}` }, 404);
    const out = typeof h === "function" ? await h(opts) : h;
    return out instanceof Response ? out : json(out);
  });
  return calls;
}

export const USER = { id: 7, email: "ria@example.org", name: "Ria", role: "user" };
export const ADMIN = { id: 1, email: "boss@example.org", name: "Admin", role: "admin" };

export function renderAt(path, { me = null, routes = {} } = {}) {
  if (me) localStorage.setItem("roadsight.token", "test-token");
  const calls = mockApi({ ...(me ? { "GET /auth/me": me } : {}), ...routes });
  const view = render(
    <MemoryRouter initialEntries={[path]}>
      <AuthProvider>
        <App />
      </AuthProvider>
    </MemoryRouter>
  );
  return { calls, ...view };
}

export const report = (over = {}) => ({
  id: 1, created_at: "2026-11-20T10:00:00+00:00", confidence: 0.82, severity: 0.52, status: "detected", notes: null,
  lat: 28.61, lon: 77.2, duplicate_of: null, model_name: "runD-clean2", boxes: [{ x1: 1, y1: 2, x2: 30, y2: 40, confidence: 0.82 }],
  original_url: "/files/original/a.jpg?e=1&s=2", annotated_url: "/files/annotated/a.jpg?e=1&s=2", heatmap_url: "/files/heat/1.jpg?e=1&s=2",
  ...over,
});

export const STATS = { total: 3, by_status: { detected: 2, "pending-review": 1, verified: 0, assigned: 0, repaired: 0, rejected: 0 }, duplicates: 0, average_severity: 0.5 };
