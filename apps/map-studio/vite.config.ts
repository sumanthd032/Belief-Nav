import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// Served by the BeliefNav API under /studio (D-0132); the dev server
// forwards API calls to the local API.
export default defineConfig({
  base: "/studio/",
  plugins: [react()],
  // The 3D view (Three.js, about 550 kB) is its own chunk, loaded only when
  // the 3D layer is switched on.
  build: { outDir: "dist", sourcemap: true, chunkSizeWarningLimit: 600 },
  server: {
    proxy: {
      "/v1": { target: "https://127.0.0.1:8443", secure: false },
    },
  },
  test: {
    environment: "jsdom",
    include: ["src/**/*.test.{ts,tsx}"],
  },
});
