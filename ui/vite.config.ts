import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/datasets": "http://localhost:5000",
      "/encode": "http://localhost:5000",
      "/search": "http://localhost:5000",
      "/pair": "http://localhost:5000",
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/testing/setup.ts"],
  },
});
