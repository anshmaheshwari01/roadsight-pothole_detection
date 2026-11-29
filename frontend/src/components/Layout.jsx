import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { useEffect, useState } from "react";
import { SITE } from "../config.js";
import { useAuth } from "../lib/auth.jsx";
import ConsentNotice from "./ConsentNotice.jsx";
import { ScrollProgress, ThemeToggle } from "./Extras.jsx";

export function Mark() {
  return (
    <svg viewBox="0 0 32 32" aria-hidden="true" focusable="false">
      <rect width="32" height="32" rx="6" fill="#1c2127" />
      <ellipse cx="16" cy="17" rx="10" ry="7" fill="#f5f4f0" />
      <ellipse cx="16" cy="17.5" rx="7" ry="4.6" fill="#1c2127" />
      <path d="M4.5 9.5 L10 12.5 M27.5 8.5 L22 12" stroke="#d9a21b" strokeWidth="2" strokeLinecap="round" fill="none" />
    </svg>
  );
}

export function Wordmark({ to = "/" }) {
  return (
    <Link to={to} className="wordmark">
      <Mark />
      <span>{SITE.name}</span>
    </Link>
  );
}

export function PublicLayout() {
  const { user } = useAuth();
  return (
    <>
      <a className="skip-link" href="#main">Skip to content</a>
      <header className="site-header">
        <ScrollProgress />
        <div className="container">
          <Wordmark />
          <nav className="nav" aria-label="Main">
            <Link to="/#how">How it works</Link>
            <ThemeToggle />

            {user ? (
              <Link className="btn" to="/app">
                Open the app
              </Link>
            ) : (
              <>
                <Link to="/login">Sign in</Link>
                <Link className="btn" to="/register">
                  Create an account
                </Link>
              </>
            )}
          </nav>
        </div>
      </header>
      <main id="main" tabIndex={-1}>
        <Outlet />
      </main>
      <footer className="site-footer">
        <div className="container">
          <div>
            <div>
              &copy; {new Date().getFullYear()} {SITE.operator}
            </div>
            <div>
              Contact: <a href={`mailto:${SITE.contactEmail}`}>{SITE.contactEmail}</a>
            </div>
          </div>
          <nav aria-label="Legal">
            <Link to="/privacy">Privacy policy</Link>
            <Link to="/terms">Terms and conditions</Link>
            <Link to="/contact">Contact us</Link>
          </nav>
        </div>
      </footer>
      <ConsentNotice />
      <a
        className="whatsapp-float"
        href="https://wa.me/918287239022?text=Hello%20RoadSight%20Pothole%20Detection"
        target="_blank"
        rel="noopener noreferrer"
        aria-label="Chat with us on WhatsApp"
      >
        WhatsApp
      </a>
      <BackToTop />
    </>
  );
}

function BackToTop() {
  const [show, setShow] = useState(false);
  useEffect(() => {
    const onScroll = () => setShow(window.scrollY > 400);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);
  if (!show) return null;
  return (
    <button type="button" className="back-to-top" onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })}>
      Back to top
    </button>
  );
}

const USER_TABS = [
  ["/app", "Dashboard", true],
  ["/app/check", "Check a photo or video"],
  ["/app/reports", "Reports"],
  ["/app/map", "Map"],
  ["/app/live", "Live camera"],
];
const ADMIN_TABS = [
  ["/app/admin/overview", "Overview"],
  ["/app/admin/users", "Users"],
  ["/app/admin/data", "Data review"],
  ["/app/admin/system", "System"],
  ["/app/admin/audit", "Audit log"],
];

export function AppShell() {
  const { user, signOut } = useAuth();
  const navigate = useNavigate();
  const isAdmin = user && user.role === "admin";
  const tab = ([to, label, end]) => (
    <NavLink key={to} to={to} end={Boolean(end)} className={({ isActive }) => (isActive ? "active" : "")}>
      {label}
    </NavLink>
  );
  return (
    <>
      <div className="appbar">
        <div className="container">
          <Wordmark to="/app" />
          <div className="who">
            <span>
              {user.name || user.email}
              {isAdmin ? " (administrator)" : ""}
            </span>
            <button
              type="button"
              className="btn btn-quiet btn-small"
              onClick={() => {
                signOut();
                navigate("/");
              }}
            >
              Sign out
            </button>
            <ThemeToggle />
          </div>
        </div>
      </div>
      <nav className="tabs" aria-label="App sections">
        <div className="container">
          {USER_TABS.map(tab)}
          {isAdmin ? <span className="group">Admin</span> : null}
          {isAdmin ? ADMIN_TABS.map(tab) : null}
        </div>
      </nav>
      <main className="container page">
        <Outlet />
      </main>
    </>
  );
}
