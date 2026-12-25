import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// index.html is the browser practice version. ultron.html is the window of the Windows app.
// "npm run dev" shows changes instantly and passes /api calls to the Python server.
export default defineConfig({
  plugins: [react()],
  build: { assetsInlineLimit: 0, rollupOptions: { input: ["index.html", "ultron.html"] } },
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
});
