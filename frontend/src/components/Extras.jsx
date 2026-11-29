import { useEffect, useState } from "react";

const KEY = "roadsight.theme";

// Dark mode: remembers the choice in this browser. Starts from the system setting if nothing is saved.
export function ThemeToggle() {
  const [dark, setDark] = useState(() => {
    try {
      const saved = localStorage.getItem(KEY);
      if (saved) return saved === "dark";
    } catch {
      /* storage blocked */
    }
    return window.matchMedia?.("(prefers-color-scheme: dark)").matches ?? false;
  });

  useEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    try {
      localStorage.setItem(KEY, dark ? "dark" : "light");
    } catch {
      /* ignore */
    }
  }, [dark]);

  return (
    <button
      type="button"
      className="btn btn-quiet btn-small theme-toggle"
      aria-pressed={dark}
      onClick={() => setDark((d) => !d)}
    >
      {dark ? "Light mode" : "Dark mode"}
    </button>
  );
}

// Thin bar at the top of the page showing how far the reader has scrolled.
export function ScrollProgress() {
  const [pct, setPct] = useState(0);
  useEffect(() => {
    const onScroll = () => {
      const max = document.documentElement.scrollHeight - window.innerHeight;
      setPct(max > 0 ? Math.min(100, (window.scrollY / max) * 100) : 0);
    };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);
  return <div className="scroll-progress" style={{ width: pct + "%" }} aria-hidden="true" />;
}
