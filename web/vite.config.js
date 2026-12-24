import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// "npm run dev" shows changes instantly and passes /api calls to the Python server.
export default defineConfig({
  plugins: [react()],
  build: { assetsInlineLimit: 0 },
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
});
