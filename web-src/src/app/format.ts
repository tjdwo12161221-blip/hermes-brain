import type { Agent, Account } from "./types"

export function ago(t?: number | null) {
  if (!t) return ""
  if (t > 1e12) t /= 1000 // 밀리초로 와도
  const s = Math.max(0, Date.now() / 1000 - t)
  if (s < 3600) return Math.max(1, Math.floor(s / 60)) + "분 전"
  if (s < 86400) return Math.floor(s / 3600) + "시간 전"
  return Math.floor(s / 86400) + "일 전"
}

export function size(n?: number | null) {
  if (!n) return ""
  return n >= 1048576 ? (n / 1048576).toFixed(1) + " MB" : Math.max(1, Math.round(n / 1024)) + " KB"
}

export function folder(p?: string | null) {
  const parts = String(p || "").split(/[\\/]+/).filter(Boolean)
  return parts.length ? parts[parts.length - 1] : ""
}

const PLAN: Record<string, string> = { max: "Max", pro: "Pro", team: "Team", enterprise: "Enterprise", free: "Free" }

export function planName(p?: string | null) {
  if (!p) return ""
  return PLAN[p.toLowerCase()] ?? p
}

export function untilDay(t?: number | null) {
  if (!t) return ""
  if (t > 1e12) t /= 1000
  const d = new Date(t * 1000)
  return "로그인 " + (d.getMonth() + 1) + "/" + d.getDate() + " 까지"
}

export function accountLine(a?: Account | null) {
  if (!a) return ""
  return [a.email, planName(a.plan), untilDay(a.expires)].filter(Boolean).join(" · ")
}

export function isGemini(a: Agent) {
  return a.key === "gemini" || a.kind === "gemini"
}

export function kindOf(a?: Agent) {
  if (!a) return ""
  return a.kind || (a.key.startsWith("claude") ? "claude" : a.key)
}

/** 이 AI 가 지금 켜져 돌 수 있나 (제미나이는 동의까지) */
export function isOn(a: Agent, consent: boolean) {
  return a.on && (!isGemini(a) || consent)
}

/** 목록에 보일 AI: 에코 (시험) 는 켰을 때만 */
export function shownAgents(agents: Agent[]) {
  return agents.filter((a) => kindOf(a) !== "echo" || a.on)
}

export function agentTitle(a: Agent) {
  return a.name ? a.label + " · " + a.name : a.label
}

/** QR SVG 글 → <img> 주소 (DOM 에 글로 안 넣음) */
export function svgUri(svg: string) {
  const bytes = new TextEncoder().encode(svg)
  let s = ""
  for (const b of bytes) s += String.fromCharCode(b)
  return "data:image/svg+xml;base64," + btoa(s)
}
