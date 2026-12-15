import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// `npm run dev` talks to a backend started with `lbd-view --dev` (port 8765, token "dev").
// `npm run build` writes into the viewer package (viewer/src/lbd_viewer/static).
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    // the page reads lbd.plot's leave-out classes (view_paths.json, figureState.ts) from the repo
    fs: { allow: [".", "../../languages/python/src/lbd/plot/view_paths.json"] },
    proxy: {
      "/api": { target: "http://127.0.0.1:8765", changeOrigin: true },
      "/docs": { target: "http://127.0.0.1:8765", changeOrigin: true },
      // a plugin's screen (plan 30e): the Host kept, so its CSP names this address
      "/plugin-ui": { target: "http://127.0.0.1:8765", changeOrigin: false },
    },
  },
  build: {
    outDir: "../src/lbd_viewer/static",
    emptyOutDir: true,
    // One script for the page (about 1.1 MB, 360 kB compressed) and one for the JSON editor, loaded
    // when a JSON window first opens (JsonWindow.tsx): the page is loaded from this computer, so
    // Vite's 500 kB hint for websites doesn't apply; the editor is split off for the start's sake.
    chunkSizeWarningLimit: 1500,
  },
});
