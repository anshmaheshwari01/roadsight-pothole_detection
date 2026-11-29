import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ADMIN, STATS, USER, json, renderAt, report } from "./helpers.jsx";

const hasEmDash = (s) => s.includes("\u2014");

describe("public pages", () => {
  it("home page says concretely what the product does and has no em dash", () => {
    renderAt("/");
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Find potholes in photos, videos and live camera feeds.");
    expect(screen.getByText("How severity is scored")).toBeTruthy();
    expect(screen.getByText("What it cannot do yet")).toBeTruthy();
    expect(screen.getAllByRole("link", { name: "Create an account" }).length).toBeGreaterThan(0);
    expect(hasEmDash(document.body.textContent)).toBe(false);
  });
  it("privacy and terms pages exist and have no em dash", () => {
    const a = renderAt("/privacy");
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Privacy policy");
    expect(hasEmDash(document.body.textContent)).toBe(false);
    a.unmount();
    renderAt("/terms");
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Terms and conditions");
    expect(hasEmDash(document.body.textContent)).toBe(false);
  });
  it("footer links to both legal pages", () => {
    renderAt("/");
    expect(screen.getByRole("link", { name: "Privacy policy" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Terms and conditions" })).toBeTruthy();
  });
  it("unknown address shows a not found page", () => {
    renderAt("/nothing-here");
    expect(screen.getByRole("heading", { name: "Page not found" })).toBeTruthy();
  });
});

describe("sign in and registration", () => {
  it("the app redirects to sign in when nobody is signed in", async () => {
    renderAt("/app/reports");
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeTruthy();
  });
  it("a user signs in and lands on the dashboard", async () => {
    const { calls } = renderAt("/login", {
      routes: {
        "POST /auth/login": { token: "t", email: USER.email, role: "user" },
        "GET /auth/me": USER, "GET /reports": [], "GET /stats": { ...STATS, total: 0 },
      },
    });
    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "ria@example.org" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "password1" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("heading", { name: "Dashboard" })).toBeTruthy();
    expect(calls.find((c) => c.path === "/auth/login")).toBeTruthy();
    expect(localStorage.getItem("roadsight.token")).toBe("t");
  });
  it("the administrator switch uses the separate admin sign in", async () => {
    const { calls } = renderAt("/login", {
      routes: { "POST /auth/admin/login": { token: "t", email: ADMIN.email, role: "admin" }, "GET /auth/me": ADMIN, "GET /admin/overview": null },
    });
    fireEvent.click(screen.getByRole("button", { name: "Administrator" }));
    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "boss@example.org" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "long-admin-password" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in as administrator" }));
    await waitFor(() => expect(calls.some((c) => c.path === "/auth/admin/login")).toBe(true));
    expect(calls.some((c) => c.path === "/auth/login")).toBe(false);
  });
  it("a wrong password shows the server's message", async () => {
    renderAt("/login", { routes: { "POST /auth/login": json({ detail: "wrong email or password" }, 401) } });
    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "a@b.co" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "whatever1" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect((await screen.findByRole("alert")).textContent).toContain("wrong email or password");
  });
  it("registration checks the passwords before calling the server", async () => {
    const { calls } = renderAt("/register");
    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "a@b.co" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "password1" } });
    fireEvent.change(screen.getByLabelText("Password again"), { target: { value: "password2" } });
    fireEvent.change(screen.getByLabelText("Date of birth"), { target: { value: "2000-01-15" } });
    fireEvent.click(screen.getByRole("button", { name: "Create the account" }));
    expect((await screen.findByRole("alert")).textContent).toContain("different");
    expect(calls.some((c) => c.path === "/auth/register")).toBe(false);
  });
  it("registration signs the new user in", async () => {
    const { calls } = renderAt("/register", {
      routes: { "POST /auth/register": { token: "t" }, "GET /auth/me": USER, "GET /reports": [], "GET /stats": { ...STATS, total: 0 } },
    });
    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "ria@example.org" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "password1" } });
    fireEvent.change(screen.getByLabelText("Password again"), { target: { value: "password1" } });
    fireEvent.change(screen.getByLabelText("Date of birth"), { target: { value: "2000-01-15" } });
    fireEvent.click(screen.getByRole("button", { name: "Create the account" }));
    expect(await screen.findByRole("heading", { name: "Dashboard" })).toBeTruthy();
    expect(JSON.parse(calls.find((c) => c.path === "/auth/register").body).email).toBe("ria@example.org");
  });
});

describe("tabs and access", () => {
  const quiet = { "GET /reports": [], "GET /stats": { ...STATS, total: 0 } };
  it("a normal user sees the user tabs and no admin tabs", async () => {
    renderAt("/app", { me: USER, routes: quiet });
    const nav = await screen.findByRole("navigation", { name: "App sections" });
    for (const t of ["Dashboard", "Check a photo or video", "Reports", "Map", "Live camera"]) expect(within(nav).getByText(t)).toBeTruthy();
    expect(within(nav).queryByText("Audit log")).toBeNull();
  });
  it("an administrator also sees the admin tabs", async () => {
    renderAt("/app", { me: ADMIN, routes: quiet });
    const nav = await screen.findByRole("navigation", { name: "App sections" });
    for (const t of ["Overview", "Users", "Data review", "System", "Audit log"]) expect(within(nav).getByText(t)).toBeTruthy();
  });
  it("a normal user who opens an admin address is sent back to the dashboard", async () => {
    renderAt("/app/admin/users", { me: USER, routes: quiet });
    expect(await screen.findByRole("heading", { name: "Dashboard" })).toBeTruthy();
  });
  it("signing out returns to the home page", async () => {
    renderAt("/app", { me: USER, routes: quiet });
    fireEvent.click(await screen.findByRole("button", { name: "Sign out" }));
    expect(await screen.findByRole("heading", { level: 1 })).toBeTruthy();
    expect(localStorage.getItem("roadsight.token")).toBeNull();
  });
});

describe("dashboard and reports", () => {
  it("empty dashboard explains how to get a first report", async () => {
    renderAt("/app", { me: USER, routes: { "GET /reports": [], "GET /stats": { ...STATS, total: 0 } } });
    expect(await screen.findByText("No reports yet")).toBeTruthy();
    expect(screen.getAllByRole("link", { name: "Check a photo or video" }).length).toBeGreaterThan(0);
  });
  it("dashboard shows the numbers it was given", async () => {
    renderAt("/app", { me: USER, routes: { "GET /reports": [report(), report({ id: 2, severity: 0.7 })], "GET /stats": STATS } });
    expect(await screen.findByText("Waiting for review")).toBeTruthy();
    expect(screen.getAllByText("3").length).toBeGreaterThan(0);
    expect(screen.getByText("Latest reports")).toBeTruthy();
  });
  it("a report opens with original, boxes and heatmap, and ten colour schemes", async () => {
    renderAt("/app/reports", { me: USER, routes: { "GET /reports": [report()] } });
    fireEvent.click(await screen.findByAltText("Report 1"));
    expect(await screen.findByAltText("Original photo")).toBeTruthy();
    expect(screen.getByAltText("Photo with boxes around the potholes")).toBeTruthy();
    const heat = screen.getByAltText("Heatmap of the detections");
    expect(heat.getAttribute("src")).toContain("/files/heat/1.jpg?e=1&s=2&scheme=turbo&mode=confidence");
    const select = screen.getByLabelText(/Colours/);
    expect(select.querySelectorAll("option").length).toBe(10);
    fireEvent.change(select, { target: { value: "inferno" } });
    expect(screen.getByAltText("Heatmap of the detections").getAttribute("src")).toContain("scheme=inferno");
    expect(screen.queryByRole("button", { name: "Save" })).toBeNull();
  });
  it("an administrator can change a report's status", async () => {
    const { calls } = renderAt("/app/reports", {
      me: ADMIN, routes: { "GET /reports": [report()], "PATCH /reports/1/status": report({ status: "verified" }) },
    });
    fireEvent.click(await screen.findByAltText("Report 1"));
    fireEvent.change(within(await screen.findByRole("dialog")).getByLabelText("Status"), { target: { value: "verified" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PATCH")).toBe(true));
    expect(JSON.parse(calls.find((c) => c.method === "PATCH").body).status).toBe("verified");
  });
  it("the tier filter narrows the list", async () => {
    renderAt("/app/reports", { me: USER, routes: { "GET /reports": [report(), report({ id: 2, severity: 0.8 })] } });
    await screen.findByAltText("Report 2");
    fireEvent.change(screen.getByLabelText(/Severity tier/), { target: { value: "high" } });
    expect(screen.queryByAltText("Report 1")).toBeNull();
    expect(screen.getByAltText("Report 2")).toBeTruthy();
  });
});

describe("map", () => {
  it("shows how many reports are on the map and how many lack GPS", async () => {
    renderAt("/app/map", { me: USER, routes: { "GET /reports": [report(), report({ id: 2, lat: null, lon: null })] } });
    expect(await screen.findByText(/1 report\(s\) on the map\. 1 of 2 have no GPS/)).toBeTruthy();
    expect(screen.getByRole("region", { name: "Map of reports" })).toBeTruthy();
    expect(screen.getByLabelText("Show where reports are concentrated")).toBeTruthy();
  });
  it("switching the density layer on does not crash", async () => {
    // jsdom has no canvas, and the density layer draws on one: give it a do-nothing drawing surface for this test
    const fakeCtx = new Proxy({}, { get: (t, k) => (k === "data" ? new Uint8ClampedArray(4) : k in t ? t[k] : () => fakeCtx), set: (t, k, v) => ((t[k] = v), true) });
    const real = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = () => fakeCtx;
    try {
      const view = renderAt("/app/map", { me: USER, routes: { "GET /reports": [report(), report({ id: 3, lat: 28.62, lon: 77.21 })] } });
      await screen.findByText(/2 report\(s\) on the map/);
      fireEvent.click(screen.getByLabelText("Show where reports are concentrated"));
      expect(screen.getByLabelText("Show where reports are concentrated").checked).toBe(true);
      expect(screen.getByRole("region", { name: "Map of reports" })).toBeTruthy();
      fireEvent.click(screen.getByLabelText("Show where reports are concentrated"));
      view.unmount();
    } finally {
      HTMLCanvasElement.prototype.getContext = real;
    }
  });
});

describe("check a photo or video", () => {
  const photoReply = {
    width: 640, height: 480, count: 1, max_severity: 0.5, shared: false, submission_id: null, annotated: "data:image/jpeg;base64,AAAA", heatmap: "x",
    detections: [{ x1: 10, y1: 10, x2: 100, y2: 80, confidence: 0.8, severity: 0.5 }], note: "Severity from a single photo is approximate.",
  };
  const pick = async (file) => fireEvent.change(await screen.findByLabelText(/Choose a file|Choose another file/), { target: { files: [file] } });
  it("sharing is off by default and the result is shown", async () => {
    const { calls } = renderAt("/app/check", { me: USER, routes: { "POST /analyze/image": photoReply } });
    await pick(new File(["x"], "road.jpg", { type: "image/jpeg" }));
    const share = await screen.findByLabelText(/Share this photo/);
    expect(share.checked).toBe(false);
    fireEvent.click(screen.getByRole("button", { name: "Check for potholes" }));
    expect(await screen.findByText(/1 pothole found/)).toBeTruthy();
    const form = calls.find((c) => c.path === "/analyze/image").body;
    expect(form.get("share")).toBe("false");
    expect(form.get("conf")).toBeNull();
  });
  it("ticking share and more sensitive is sent to the server", async () => {
    const { calls } = renderAt("/app/check", { me: USER, routes: { "POST /analyze/image": { ...photoReply, shared: true, submission_id: 4 } } });
    await pick(new File(["x"], "road.png", { type: "image/png" }));
    fireEvent.click(await screen.findByLabelText(/Share this photo/));
    fireEvent.click(screen.getByLabelText(/More sensitive/));
    fireEvent.change(screen.getByLabelText(/Conditions in the photo/), { target: { value: "night" } });
    fireEvent.click(screen.getByRole("button", { name: "Check for potholes" }));
    expect(await screen.findByText(/shared for review/)).toBeTruthy();
    const form = calls.find((c) => c.path === "/analyze/image").body;
    expect([form.get("share"), form.get("conf"), form.get("condition")]).toEqual(["true", "0.25", "night"]);
  });
  it("a file that is not a photo or video is refused", async () => {
    renderAt("/app/check", { me: USER });
    await pick(new File(["x"], "notes.txt", { type: "text/plain" }));
    expect((await screen.findByRole("alert")).textContent).toContain("Choose a photo");
  });
  it("a video becomes a job that is followed until it is done", async () => {
    const result = {
      duration_seconds: 6, fps: 25, step: 6, samples_analyzed: 24, unique_potholes: 1, shared_frames: 0, note: "A pothole counts once it is seen in 2 or more sampled pictures.",
      samples: [{ t: 0.1, boxes: [] }], tracks: [{ id: 1, first_t: 1, last_t: 3, best_confidence: 0.8, severity: 0.5, seen_in_samples: 5, thumb: "data:image/jpeg;base64,AAAA" }],
    };
    const { calls } = renderAt("/app/check", {
      me: USER,
      routes: { "POST /analyze/video": { job: "abc", status: "queued" }, "GET /analyze/video/abc": { job: "abc", status: "done", progress: 1, error: null, result } },
    });
    await pick(new File(["x"], "drive.mp4", { type: "video/mp4" }));
    fireEvent.click(await screen.findByRole("button", { name: "Check for potholes" }));
    expect(await screen.findByText(/1 pothole counted in 6 seconds/, {}, { timeout: 4000 })).toBeTruthy();
    expect(calls.some((c) => c.path === "/analyze/video/abc")).toBe(true);
    expect(screen.getByAltText("Pothole 1, best picture")).toBeTruthy();
  });
  it("a server error is shown in plain words", async () => {
    renderAt("/app/check", { me: USER, routes: { "POST /analyze/image": json({ detail: "Hourly limit reached (60 images). Try again later." }, 429) } });
    await pick(new File(["x"], "a.jpg", { type: "image/jpeg" }));
    fireEvent.click(await screen.findByRole("button", { name: "Check for potholes" }));
    expect((await screen.findByRole("alert")).textContent).toContain("Hourly limit");
  });
});

describe("live camera", () => {
  it("explains itself when the browser has no camera access", async () => {
    renderAt("/app/live", { me: USER });
    fireEvent.click(await screen.findByRole("button", { name: "Start" }));
    expect((await screen.findByRole("alert")).textContent).toContain("cannot open the camera");
  });
  it("saving reports is off by default", async () => {
    renderAt("/app/live", { me: USER });
    expect((await screen.findByLabelText(/Save reports/)).checked).toBe(false);
  });
});

describe("administrator pages", () => {
  it("overview shows the counts", async () => {
    const days = Array.from({ length: 14 }, (_, i) => ({ day: `2026-11-${String(i + 10).padStart(2, "0")}`, count: i }));
    renderAt("/app/admin/overview", {
      me: ADMIN,
      routes: {
        "GET /admin/overview": {
          users_total: 12, users_active: 11, users_new_7d: 3, logins_24h: 5, reports_total: 40, reports_without_owner: 7, reports_with_gps: 20, duplicates: 2,
          average_severity: 0.51, by_status: { detected: 30, "pending-review": 5, verified: 3, assigned: 1, repaired: 1, rejected: 0 }, reports_per_day: days,
          severity_histogram: Array.from({ length: 10 }, (_, i) => ({ from: i / 10, to: (i + 1) / 10, count: i })), top_users: [{ id: 2, email: "x@y.co", name: null, reports: 9 }],
        },
      },
    });
    expect(await screen.findByText("Reports without an owner")).toBeTruthy();
    expect(screen.getAllByText("12").length).toBeGreaterThan(0);
    expect(screen.getByText("x")).toBeTruthy();
  });
  it("users page lists accounts and asks twice before disabling one", async () => {
    const users = [
      { id: 1, email: "boss@example.org", name: "Admin", role: "admin", is_active: true, created_at: "2026-11-01T00:00:00+00:00", last_login: null, reports: 0, last_report: null, avg_severity: null },
      { id: 7, email: "ria@example.org", name: "Ria", role: "user", is_active: true, created_at: "2026-11-02T00:00:00+00:00", last_login: null, reports: 0, last_report: null, avg_severity: null },
    ];
    const { calls } = renderAt("/app/admin/users", { me: ADMIN, routes: { "GET /admin/users": users, "PATCH /admin/users/7": { id: 7, is_active: false } } });
    const btn = await screen.findByRole("button", { name: "Disable" });
    fireEvent.click(btn);
    expect(calls.some((c) => c.method === "PATCH")).toBe(false);
    fireEvent.click(screen.getByRole("button", { name: "Click again to confirm" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PATCH")).toBe(true));
    expect(screen.getByText("managed by script")).toBeTruthy();
  });
  it("data review: the model's boxes can be accepted, or the photo marked as having no pothole", async () => {
    const sub = {
      id: 5, user_email: "ria@example.org", created_at: "2026-11-21T08:00:00+00:00", condition: "night", source: "photo", width: 640, height: 480,
      status: "pending", image_url: "/files/contrib/z.jpg?e=1&s=2", predicted_boxes: [{ x1: 10, y1: 20, x2: 110, y2: 120, confidence: 0.9, severity: 0.5 }],
    };
    const summary = { by_status: { pending: 1, accepted: 0, rejected: 0 }, accepted_by_split_and_condition: [], pending_by_condition: [], folder: "x" };
    const { calls } = renderAt("/app/admin/data", {
      me: ADMIN,
      routes: { "GET /admin/submissions": [sub], "GET /admin/dataset/summary": summary, "POST /admin/submissions/5/accept": { id: 5, dataset_name: "u000005", split: "test", boxes: 1 } },
    });
    expect(await screen.findByText("Photo #5")).toBeTruthy();
    expect(screen.getByText(/1 box\(es\) now/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Remove all boxes" }));
    expect(screen.getByRole("button", { name: "Add to the dataset with these boxes" }).disabled).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "Reset to the model's boxes" }));
    fireEvent.click(screen.getByRole("button", { name: "Add to the dataset with these boxes" }));
    await waitFor(() => expect(calls.some((c) => c.path === "/admin/submissions/5/accept")).toBe(true));
    const body = JSON.parse(calls.find((c) => c.path === "/admin/submissions/5/accept").body);
    expect(body).toEqual({ boxes: [{ x1: 10, y1: 20, x2: 110, y2: 120 }], split: "test" });
    expect(await screen.findByText("Nothing waiting for review")).toBeTruthy();
  });
  it("data review: rejecting needs a second click", async () => {
    const sub = { id: 6, user_email: "a@b.co", created_at: "2026-11-21T08:00:00+00:00", condition: "fog", source: "photo", width: 320, height: 240, status: "pending", image_url: "/files/contrib/q.jpg?e=1&s=2", predicted_boxes: [] };
    const { calls } = renderAt("/app/admin/data", {
      me: ADMIN,
      routes: { "GET /admin/submissions": [sub], "GET /admin/dataset/summary": { by_status: { pending: 1, accepted: 0, rejected: 0 }, accepted_by_split_and_condition: [] }, "POST /admin/submissions/6/reject": { id: 6, status: "rejected" } },
    });
    fireEvent.click(await screen.findByRole("button", { name: "Reject and delete" }));
    expect(calls.some((c) => c.path.endsWith("/reject"))).toBe(false);
    fireEvent.click(screen.getByRole("button", { name: "Click again to delete the photo" }));
    await waitFor(() => expect(calls.some((c) => c.path.endsWith("/reject"))).toBe(true));
  });
  it("system page warns when login is off", async () => {
    renderAt("/app/admin/system", {
      me: ADMIN,
      routes: { "GET /admin/health": { status: "ok", login_required: false, model: "runD-clean2", model_loaded: true, conf_threshold: 0.4, imgsz: 640, gpu: "GPU", uptime_seconds: 3700, database_mb: 1.2, storage_mb: 33, reports: 62, users: 2, live_sessions: [] } },
    });
    expect(await screen.findByText(/Login is switched off/)).toBeTruthy();
    expect(screen.getByText("1 h 1 min")).toBeTruthy();
  });
  it("audit log can be searched", async () => {
    const rows = [
      { id: 2, ts: "2026-11-21T08:00:00+00:00", user_id: 1, email: "boss@example.org", action: "admin_login", detail: "", ip: "1.2.3.4" },
      { id: 1, ts: "2026-11-21T07:00:00+00:00", user_id: null, email: null, action: "login_failed", detail: "x@y.co", ip: "5.6.7.8" },
    ];
    renderAt("/app/admin/audit", { me: ADMIN, routes: { "GET /admin/audit": rows } });
    await screen.findByText("admin_login");
    fireEvent.change(screen.getByLabelText("Search"), { target: { value: "failed" } });
    expect(screen.queryByText("admin_login")).toBeNull();
    expect(screen.getByText("login_failed")).toBeTruthy();
  });
});
