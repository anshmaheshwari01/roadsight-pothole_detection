import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// While developing, the page runs on :5173 and forwards API calls to the backend on :8000,
// so the code can use plain relative addresses (/auth/login) both here and when deployed.
const BACKEND = "http://127.0.0.1:8000";
const forwarded = ["/auth", "/admin", "/reports", "/stats", "/files", "/live", "/analyze", "/heatmap", "/health"];

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    strictPort: true,
    proxy: Object.fromEntries(forwarded.map((p) => [p, BACKEND])),
  },
  test: { environment: "jsdom", globals: true, setupFiles: "./src/test/setup.js", css: false },
});
