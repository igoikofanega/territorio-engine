/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Sin proxy: desde el ADR 0008 no hay API. Todo lo que pide el navegador son ficheros
// de public/ (capas/ y datos/), los mismos que se suben tal cual a S3.
export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    port: 5173,
  },
  test: {
    environment: "jsdom",
    include: ["src/**/*.test.{ts,tsx}"],
  },
});
