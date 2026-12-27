import { resolve } from "node:path";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// Two pages from one codebase: the customer portal at "/" and the staff console at "/console/".
// In development, Vite proxies the API paths to the backend so the browser sees a single origin
// (cookies just work, no CORS).
const API = process.env.API_URL ?? "http://127.0.0.1:8000";
const proxied = ["/auth", "/tickets", "/me", "/staff", "/approvals", "/audit", "/health", "/tools"];

export default defineConfig({
  base: "/",
  plugins: [react()],
  build: {
    rollupOptions: { input: { portal: resolve(__dirname, "index.html"), console: resolve(__dirname, "console/index.html") } },
  },
  server: { port: 5173, proxy: Object.fromEntries(proxied.map((p) => [p, API])) },
  test: { environment: "jsdom", globals: true, setupFiles: ["./src/test/setup.ts"], css: false },
});
