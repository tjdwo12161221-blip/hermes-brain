import { StrictMode } from "react"
import { createRoot } from "react-dom/client"
import "@/index.css"
import "./app.css"
import { followSystemTheme } from "@/lib/theme"
import { App } from "./App"

// 컨트롤 앱 (127.0.0.1:47621). 서버 글은 React 글로만 넣음 (innerHTML 안 씀). QR 은 그림 (data: 주소) 으로만.
followSystemTheme()
createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
