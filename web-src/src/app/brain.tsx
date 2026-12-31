import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react"
import { api, call, errText } from "./api"
import type { DevState, Session, WebState } from "./types"

// 1.1 과 같은 빠르기: 상태 5 초 · 세션 목록 30 초 · 오류 글 5 초
const POLL_MS = 5000
const SES_MS = 30000
const FLASH_MS = 5000

interface Brain {
  S: WebState | null
  down: boolean
  ses: Session[] | null
  sesErr: boolean
  dev: DevState | null
  msg: string
  load: () => Promise<void>
  loadSes: () => Promise<void>
  flash: (msg: string) => void
  /** POST /api/web/<name> → 됐나. 오류는 글로 띄움. 끝나면 상태 (+ ses 면 세션 목록) 를 다시 읽음 */
  act: (name: string, body: unknown, ses?: boolean) => Promise<boolean>
}

const Ctx = createContext<Brain | null>(null)

export function useBrain() {
  const b = useContext(Ctx)
  if (!b) throw new Error("BrainProvider 밖")
  return b
}

export function BrainProvider({ children }: { children: ReactNode }) {
  const [S, setS] = useState<WebState | null>(null)
  const [down, setDown] = useState(false)
  const [ses, setSes] = useState<Session[] | null>(null)
  const [sesErr, setSesErr] = useState(false)
  const [dev, setDev] = useState<DevState | null>(null)
  const [flashMsg, setFlashMsg] = useState("")
  const flashT = useRef<number | undefined>(undefined)

  const flash = useCallback((m: string) => {
    window.clearTimeout(flashT.current)
    setFlashMsg(m)
    flashT.current = window.setTimeout(() => setFlashMsg(""), FLASH_MS)
  }, [])

  const load = useCallback(async () => {
    let ok = true
    try {
      setS(await api<WebState>("state"))
      setDown(false)
    } catch {
      ok = false
      setDown(true)
    }
    if (!ok) return
    try {
      setDev(await call<DevState>("/api/state")) // 가상 기기 약속 = 기기에 보이는 세션 (숫자 줄)
    } catch {
      setDev(null)
    }
  }, [])

  const loadSes = useCallback(async () => {
    try {
      const d = await api<{ sessions?: Session[] }>("sessions")
      setSes(d.sessions || [])
      setSesErr(false)
    } catch {
      setSesErr(true)
    }
  }, [])

  const act = useCallback(
    async (name: string, body: unknown, withSes = false) => {
      let ok = true
      try {
        await api(name, body)
      } catch (e) {
        ok = false
        flash(errText(e))
      }
      await load()
      if (withSes) await loadSes()
      return ok
    },
    [flash, load, loadSes],
  )

  useEffect(() => {
    load()
    loadSes()
    const a = window.setInterval(load, POLL_MS)
    const b = window.setInterval(loadSes, SES_MS)
    return () => {
      window.clearInterval(a)
      window.clearInterval(b)
      window.clearTimeout(flashT.current)
    }
  }, [load, loadSes])

  const msg = flashMsg // 끊김은 머리 아래 안내 칸 (App 의 Down) 이 늘 보여 줌
  return <Ctx.Provider value={{ S, down, ses, sesErr, dev, msg, load, loadSes, flash, act }}>{children}</Ctx.Provider>
}
