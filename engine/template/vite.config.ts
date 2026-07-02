import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// base: "./" makes built asset URLs relative so the app can be served
// from any subpath (e.g. /preview/<project-id>/) or a CDN root.
export default defineConfig({
  plugins: [react()],
  base: "./",
  build: {
    outDir: "dist",
    emptyOutDir: true,
  },
});
