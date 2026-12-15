import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// 개발: npm run dev → http://127.0.0.1:5173/app/ (API는 FastAPI 8000으로 넘김)
// 완성본: npm run build → ../api/static (FastAPI가 /app으로 띄움)
const API = "http://127.0.0.1:8000";

export default defineConfig({
  base: "/app/",
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    proxy: Object.fromEntries(["/reverse", "/geocode", "/address", "/app-config", "/route", "/zone"].map((p) => [p, API])),
  },
  build: { outDir: "../api/static", emptyOutDir: true },
});
