import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/health": "http://127.0.0.1:8080",
      "/triage": "http://127.0.0.1:8080",
      "/ingest": "http://127.0.0.1:8080",
      "/cases": "http://127.0.0.1:8080",
      "/quality": "http://127.0.0.1:8080",
      "/evals": "http://127.0.0.1:8080",
      "/routing": "http://127.0.0.1:8080",
      "/bench": "http://127.0.0.1:8080",
      "/meta": "http://127.0.0.1:8080",
      "/prewarm": "http://127.0.0.1:8080",
    },
  },
  build: {
    outDir: "dist",
    emptyOutDir: true,
  },
});
