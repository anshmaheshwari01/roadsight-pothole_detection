import { useEffect, useState } from "react";

const KEY = "roadsight.theme";

// Dark mode: remembers the choice in this browser. Starts dark if nothing is saved.
// The site's base theme is dark, so the attribute is only set to "light" for the daylight variant.
export function ThemeToggle() {
  const [dark, setDark] = useState(() => {
    try {
      const saved = localStorage.getItem(KEY);
      if (saved) return saved === "dark";
    } catch {
      /* storage blocked */
    }
    return true; // the deep-space theme is the default; light is an opt-in daylight mode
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

// Fades each [data-reveal] element up once it scrolls into view. The per-element delay comes from an
// inline --rd value. With reduced motion, or without IntersectionObserver, everything shows at once.
export function useReveal(deps = []) {
  useEffect(() => {
    const items = document.querySelectorAll("[data-reveal]:not(.in)");
    if (!items.length) return undefined;
    const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
    if (reduced || typeof IntersectionObserver !== "function") {
      items.forEach((el) => el.classList.add("in"));
      return undefined;
    }
    const io = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add("in");
            io.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.18, rootMargin: "0px 0px -8% 0px" }
    );
    items.forEach((el) => io.observe(el));
    return () => io.disconnect();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
}
