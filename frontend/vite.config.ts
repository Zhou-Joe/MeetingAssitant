import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      // REST API
      "/api": {
        target: "http://localhost:7860",
        changeOrigin: true,
      },
      // WebSocket for live audio streaming
      "/ws": {
        target: "ws://localhost:7860",
        ws: true,
        changeOrigin: true,
      },
    },
  },
});
