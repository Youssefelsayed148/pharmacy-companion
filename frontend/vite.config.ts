import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { VitePWA } from "vite-plugin-pwa";

// The app talks to the backend through /api (nginx in Docker, this proxy in development).
const backend = process.env.BACKEND_URL ?? "http://localhost:8000";

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    VitePWA({
      registerType: "autoUpdate",
      includeAssets: ["icon.svg"],
      manifest: {
        name: "Pharmacy Companion",
        short_name: "Companion",
        description: "What needs action in the pharmacy today.",
        start_url: "/",
        display: "standalone",
        // Manifest colors must be literal values; they match the light theme tokens in src/theme/theme.css.
        theme_color: "#0F766E",
        background_color: "#F4F6FA",
        icons: [
          { src: "icon-192.png", sizes: "192x192", type: "image/png" },
          { src: "icon-512.png", sizes: "512x512", type: "image/png" },
          { src: "icon-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
        ],
      },
      // Cache only the app shell. Data always comes from the live backend.
      workbox: { navigateFallback: "/index.html", navigateFallbackDenylist: [/^\/api\//], runtimeCaching: [] },
    }),
  ],
  server: {
    port: 5173,
    proxy: { "/api": { target: backend, rewrite: (p) => p.replace(/^\/api/, "") } },
  },
});
