import path from "node:path"
import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vite"

// 진입점 하나씩 빌드 → hermes/web 에 평평한 이름 (app.js · app.css · device-ui.js · device-ui.css)
// 사용자 PC 엔 node 없음: 빌드 결과만 커밋. 조각 · 해시 이름 · 외부 글꼴 없음 (CSP = 'self' 만).
const ENTRIES: Record<string, string> = { app: "src/app/main.tsx", "device-ui": "src/device-ui/main.tsx" }

export default defineConfig(({ mode }) => {
  const entry = ENTRIES[mode] ? mode : "app"
  return {
    base: "/web/",
    plugins: [react(), tailwindcss()],
    resolve: { alias: { "@": path.resolve(import.meta.dirname, "./src") } },
    build: {
      outDir: path.resolve(import.meta.dirname, "../hermes/web"),
      emptyOutDir: false,
      cssCodeSplit: false,
      modulePreload: false,
      assetsInlineLimit: 100_000_000,
      sourcemap: false,
      rollupOptions: {
        input: { [entry]: path.resolve(import.meta.dirname, ENTRIES[entry]) },
        output: {
          format: "es",
          entryFileNames: "[name].js",
          assetFileNames: (a) => (a.names?.[0] ?? a.name ?? "").endsWith(".css") ? entry + ".css" : "[name][extname]",
          codeSplitting: false,
        },
      },
    },
  }
})
