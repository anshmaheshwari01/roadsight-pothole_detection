// Run before launching:  npm run build  then  npm run prelaunch
// Fails (exit code 1) while any rule from the project's launch gate and design rules is broken.
// It cannot judge copy or photos, so a manual checklist is printed at the end.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));

function walk(dir, out = []) {
  if (!fs.existsSync(dir)) return out;
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, e.name);
    if (e.name === "node_modules" || e.name === "test") continue;
    if (e.isDirectory()) walk(p, out);
    else out.push(p);
  }
  return out;
}

function hexToHsl(hex) {
  let h = hex.replace("#", "");
  if (h.length === 3) h = h.split("").map((c) => c + c).join("");
  const r = parseInt(h.slice(0, 2), 16) / 255, g = parseInt(h.slice(2, 4), 16) / 255, b = parseInt(h.slice(4, 6), 16) / 255;
  const max = Math.max(r, g, b), min = Math.min(r, g, b), d = max - min;
  const l = (max + min) / 2;
  if (d === 0) return { h: 0, s: 0, l };
  const s = d / (1 - Math.abs(2 * l - 1));
  let hue = max === r ? ((g - b) / d) % 6 : max === g ? (b - r) / d + 2 : (r - g) / d + 4;
  hue = (hue * 60 + 360) % 360;
  return { h: hue, s, l };
}

const RULES = [
  { id: "em-dash", re: /\u2014/, msg: "em dash", exts: [".js", ".jsx", ".css", ".html", ".svg", ".txt"] },
  { id: "emoji", re: /\p{Extended_Pictographic}/u, msg: "emoji", exts: [".js", ".jsx", ".html", ".svg"] },
  { id: "gradient", re: /(linear|radial|conic)-gradient/i, msg: "gradient", exts: [".css", ".jsx", ".js", ".html"] },
  { id: "pill", re: /border-radius:\s*(\d{2,}px|\d+rem)/i, msg: "large border radius", exts: [".css"], test: (m) => parseFloat(m[1]) >= 30 || (m[1].endsWith("rem") && parseFloat(m[1]) >= 1.9) },
  { id: "motion", re: /@keyframes|IntersectionObserver|animation-timeline|scroll-behavior:\s*smooth|parallax|framer-motion|\bAOS\b|mousemove|cursor:\s*url/i, msg: "animation or cursor effect", exts: [".css", ".jsx", ".js", ".html"] },
  { id: "made-with", re: /made with|built with|powered by|generated (by|with)|created with (claude|ai|lovable|bolt|v0|replit)/i, msg: "'made with' style tag", exts: [".jsx", ".js", ".html", ".css", ".svg"] },
  { id: "placeholder", re: /lorem ipsum|\bTODO\b|\bFIXME\b|example\.com|your@email|coming soon/i, msg: "placeholder text", exts: [".jsx", ".js", ".html"] },
];

export function runChecks(root) {
  const problems = [];
  const add = (file, line, msg) => problems.push({ file: path.relative(root, file), line, msg });
  const files = [
    ...walk(path.join(root, "src")),
    ...walk(path.join(root, "public")),
    path.join(root, "index.html"),
    path.join(root, "dist", "index.html"),
    ...walk(path.join(root, "dist", "assets")).filter((f) => f.endsWith(".css")),
  ].filter((f) => fs.existsSync(f));

  for (const f of files) {
    const ext = path.extname(f);
    if (![".js", ".jsx", ".css", ".html", ".svg", ".txt"].includes(ext)) continue;
    if (f.endsWith("heatStops.js")) continue;
    const lines = fs.readFileSync(f, "utf8").split("\n");
    lines.forEach((text, i) => {
      for (const r of RULES) {
        if (!r.exts.includes(ext)) continue;
        if (r.id === "placeholder" && f.endsWith("config.js")) continue;
        const m = text.match(r.re);
        if (m && (!r.test || r.test(m))) add(f, i + 1, `${r.msg}: ${text.trim().slice(0, 80)}`);
      }
      if (ext === ".css" || ext === ".jsx") {
        for (const hx of text.match(/#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b/g) || []) {
          const { h, s } = hexToHsl(hx);
          if (h >= 255 && h <= 320 && s > 0.2) add(f, i + 1, `purple-ish colour ${hx}`);
        }
      }
    });
  }

  // launch gate
  const cfg = path.join(root, "src", "config.js");
  if (fs.existsSync(cfg)) {
    const c = fs.readFileSync(cfg, "utf8");
    for (const k of ["operator", "contactEmail", "domain"]) {
      const m = c.match(new RegExp(`${k}:\\s*"([^"]*)"`));
      if (!m || !m[1] || m[1] === "REPLACE_ME") add(cfg, 0, `SITE.${k} is not filled in`);
    }
    const mail = c.match(/contactEmail:\s*"([^"]*)"/);
    if (mail && mail[1] !== "REPLACE_ME" && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(mail[1])) add(cfg, 0, "SITE.contactEmail is not an email address");
    if (!/legalReviewed:\s*true/.test(c)) add(cfg, 0, "SITE.legalReviewed is false: a qualified person must read the privacy policy and terms first");
  }
  for (const need of ["public/favicon.svg", "public/favicon.ico", "public/apple-touch-icon.png", "src/pages/Legal.jsx"]) {
    if (!fs.existsSync(path.join(root, need))) add(path.join(root, need), 0, "file is missing");
  }
  const idx = fs.existsSync(path.join(root, "index.html")) ? fs.readFileSync(path.join(root, "index.html"), "utf8") : "";
  if (!/rel="icon"/.test(idx)) add(path.join(root, "index.html"), 0, "no favicon link");
  const app = fs.readFileSync(path.join(root, "src", "App.jsx"), "utf8");
  for (const route of ['path="privacy"', 'path="terms"']) if (!app.includes(route)) add(path.join(root, "src", "App.jsx"), 0, `missing route ${route}`);
  if (!fs.existsSync(path.join(root, "dist", "index.html"))) add(path.join(root, "dist"), 0, "the site is not built yet (npm run build)");
  return problems;
}

const MANUAL = [
  "Read every page out loud. Is each sentence concrete and true? Any number must be a real measured result with its conditions.",
  "No stock or AI-made photos anywhere. Only your own screenshots and diagrams.",
  "Open the site on a phone and a laptop: sign up, sign in, check a photo, open Reports and Map, sign out.",
  "Open the site from the real domain over https. Check the favicon shows in the browser tab and the page title is right.",
  "Sign in as each administrator. Check a normal user cannot open any admin tab.",
  "Look at the page source and the footer for any 'made with' badge added by a host.",
  "Have a qualified person review the privacy policy and terms, then set legalReviewed to true.",
];

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const problems = runChecks(path.resolve(here, ".."));
  if (problems.length) {
    console.log(`\n${problems.length} problem(s) to fix before launch:\n`);
    for (const p of problems) console.log(`  ${p.file}${p.line ? ":" + p.line : ""}  ${p.msg}`);
  } else {
    console.log("\nAutomatic checks passed.");
  }
  console.log("\nChecks a program cannot do. Tick each one yourself:");
  MANUAL.forEach((m) => console.log("  [ ] " + m));
  process.exit(problems.length ? 1 : 0);
}
