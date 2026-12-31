// 뇌와 이야기 (1.1 의 api() 그대로): 같은 주소 fetch · 머리말 X-Hermes-Web: 1 · POST 는 JSON 본문.
// 401 (웹 키 쿠키 없음 · 틀림) = 화면 전체를 안내 한 줄로 바꾸고 읽기를 멈춤.

export const DOWN = "뇌에 연결이 안 돼요"
export const LOCKED = "로그인이 필요해요"
/** 안내에 적는 명령 (PATH 에 안 넣음 → 전체 경로, PowerShell 에 그대로 붙여 넣음) */
export const CLI = "~\\hermes-brain\\bin\\hermes.exe"

let locked: string | null = null
let onLock: ((msg: string) => void) | null = null

export function whenLocked(f: (msg: string) => void) {
  onLock = f
  if (locked !== null) f(locked)
}

function lock(msg: string) {
  if (locked !== null) return
  locked = msg
  onLock?.(msg)
}

export async function call<T = Record<string, unknown>>(url: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = { "X-Hermes-Web": "1" }
  const opt: RequestInit = { headers, cache: "no-store" }
  if (body !== undefined) {
    opt.method = "POST"
    headers["Content-Type"] = "application/json"
    opt.body = JSON.stringify(body)
  }
  let r: Response
  try {
    r = await fetch(url, opt)
  } catch {
    throw new Error(DOWN)
  }
  let d: { error?: string } = {}
  try {
    const j = await r.json()
    if (j && typeof j === "object") d = j
  } catch {
    /* 빈 몸통 */
  }
  if (r.status === 401) lock(d.error || LOCKED)
  if (!r.ok) throw new Error(d.error || "요청이 안 됐어요 (" + r.status + ")")
  return d as T
}

/** /api/web/<name> (GET = body 없음) */
export function api<T = Record<string, unknown>>(name: string, body?: unknown) {
  return call<T>("/api/web/" + name, body)
}

export function errText(e: unknown) {
  return e instanceof Error ? e.message : String(e)
}
