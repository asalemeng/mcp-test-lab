/// <reference types="vitest" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The build goes into the Python package, so `pip install` ships the UI without Node.js.
export default defineConfig({
  plugins: [react()],
  build: { outDir: "../src/mtl/ui/static", emptyOutDir: true, assetsDir: "assets" },
  server: { proxy: { "/api": "http://127.0.0.1:8765" } },
  test: { environment: "jsdom", globals: true },
});
