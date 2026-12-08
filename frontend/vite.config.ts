import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const backend = process.env.API_URL ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    // In development the dashboard runs on Vite and talks to the backend through this proxy.
    proxy: {
      "/api": backend,
      "/ws": { target: backend.replace(/^http/, "ws"), ws: true },
    },
  },
});
