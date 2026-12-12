import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: "127.0.0.1",
    port: 5180,
    strictPort: true,
    // The browser only ever talks to one origin, so cookies work and CORS stays off.
    // changeOrigin must stay false (the string shorthand turns it on): the API compares the
    // Host and Origin headers to reject requests from other sites.
    proxy: { "/api": { target: "http://127.0.0.1:8010", changeOrigin: false } },
  },
  test: {
    environment: "jsdom",
    setupFiles: "./src/test/setup.ts",
    restoreMocks: true,
    unstubGlobals: true,
  },
});
