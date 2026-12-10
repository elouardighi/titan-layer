import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  build: { outDir: "dist", emptyOutDir: true, target: "es2022" },
  server: {
    port: 5173,
    proxy: {
      "/api": "http://127.0.0.1:1234",
      "/v1": "http://127.0.0.1:1234",
      "/ws": { target: "ws://127.0.0.1:1234", ws: true },
      "/health": "http://127.0.0.1:1234",
      "/metrics": "http://127.0.0.1:1234",
    },
  },
});
