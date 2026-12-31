import { useEffect, useMemo, useState } from "react"
import { ListPlusIcon, SearchIcon } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog"
import { InputGroup, InputGroupAddon, InputGroupInput } from "@/components/ui/input-group"
import { Spinner } from "@/components/ui/spinner"
import { device } from "./bridge"
import { Logo } from "./session-tabs"
import { useBackClose } from "./back-close"

// 옆 칸 탭 줄 끝 「＋」 = PC 세션 더하기: 아직 기기에 안 보이는 PC 세션을 골라 기기 목록에 켬 (첫 화면 스위치와 같음).
// 뇌 GET /api/pc/sessions · POST /api/pc/pick (가상 기기에만 있는 주소). 켠 뒤 그 탭이 생기면 바로 그 칸으로.

type Row = { agent: string; kind?: string; id: string; title?: string; name?: string; cwd?: string; mtime?: number; state?: string }

const FEW = 30
const WAIT_MS = 8000

function ago(t?: number) {
  if (!t) return ""
  const s = Math.max(0, Date.now() / 1000 - (t > 1e12 ? t / 1000 : t))
  if (s < 3600) return Math.max(1, Math.floor(s / 60)) + "분 전"
  if (s < 86400) return Math.floor(s / 3600) + "시간 전"
  return Math.floor(s / 86400) + "일 전"
}

const folder = (p?: string) => String(p || "").split(/[\\/]+/).filter(Boolean).pop() ?? ""

/** 기기가 다음 상태에서 그 탭을 만들면 그 칸으로 (WAIT_MS 안에 안 생기면 그냥 끝). */
function selectWhenShown(key: string): Promise<void> {
  const d = device()
  if (!d) return Promise.resolve()
  return new Promise((done) => {
    let off: (() => void) | null = null
    const end = () => {
      off?.()
      off = null
      clearTimeout(timer)
      done()
    }
    const timer = setTimeout(end, WAIT_MS)
    off = d.subscribe((s) => {
      if (s.tabs.some((t) => t.id === key)) {
        d.select(key)
        end()
      }
    })
  })
}

export function AddSession() {
  const [open, setOpen] = useState(false)
  const [rows, setRows] = useState<Row[] | null>(null)
  const [err, setErr] = useState("")
  const [q, setQ] = useState("")
  const [busy, setBusy] = useState("")

  useEffect(() => {
    if (!open) return
    let live = true
    setRows(null)
    setErr("")
    setQ("")
    fetch("/api/pc/sessions")
      .then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
      .then((j) => live && setRows(Array.isArray(j.sessions) ? j.sessions : []))
      .catch(() => {
        if (!live) return
        setRows([])
        setErr("목록을 못 읽었어요 · 닫고 다시 열어 주세요")
      })
    return () => {
      live = false
    }
  }, [open])

  const words = q.trim().toLowerCase()
  const shown = useMemo(() => {
    const all = rows ?? []
    const hit = words ? all.filter((r) => [r.name, r.title, r.cwd].some((x) => (x || "").toLowerCase().includes(words))) : all
    return hit.slice(0, FEW)
  }, [rows, words])

  async function add(r: Row) {
    const key = `${r.agent}:${r.id}`
    setBusy(key)
    setErr("")
    try {
      const res = await fetch("/api/pc/pick", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ agent: r.agent, id: r.id, on: true }),
      })
      const j = await res.json().catch(() => ({}))
      if (!j.ok) throw new Error(String(j.error || "못 더했어요"))
      await selectWhenShown(key)
      setOpen(false)
    } catch (e) {
      setErr(e instanceof Error ? e.message : "못 더했어요")
    }
    setBusy("")
  }

  useBackClose(open, () => setOpen(false))
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger
        render={
          <Button
            variant="ghost"
            size="icon"
            className="size-11 shrink-0 flex-col gap-0.5 rounded-xl text-muted-foreground md:size-8"
            aria-label="PC 세션 더하기"
            title="PC 세션 더하기"
          />
        }
      >
        <ListPlusIcon />
        <span className="text-[11px] leading-none md:hidden">더하기</span>
      </DialogTrigger>
      <DialogContent className="flex max-h-[80dvh] flex-col gap-3 sm:max-w-md">
        <DialogHeader>
          <DialogTitle>PC 세션 더하기</DialogTitle>
          <DialogDescription>고르면 기기 목록에도 보여요.</DialogDescription>
        </DialogHeader>
        <InputGroup className="h-11 shrink-0">
          <InputGroupAddon>
            <SearchIcon />
          </InputGroupAddon>
          <InputGroupInput className="h-full" type="search" placeholder="세션 검색" value={q} onChange={(e) => setQ(e.target.value)} aria-label="세션 검색" />
        </InputGroup>
        {err ? <p className="text-sm text-destructive">{err}</p> : null}
        <div className="-mx-2 min-h-24 overflow-y-auto" data-slot="add-session-list">
          {rows === null ? (
            <Spinner className="mx-auto my-6" aria-label="목록 읽는 중" />
          ) : !shown.length && err ? null : !shown.length ? (
            <p className="px-2 py-6 text-center text-sm text-muted-foreground">{words ? "맞는 세션이 없어요" : "PC 세션이 모두 기기에 보이는 중이에요"}</p>
          ) : (
            shown.map((r) => {
              const key = `${r.agent}:${r.id}`
              const sub = [folder(r.cwd), ago(r.mtime)].filter(Boolean).join(" · ")
              return (
                <button
                  key={key}
                  type="button"
                  disabled={!!busy}
                  onClick={() => add(r)}
                  className="flex min-h-14 w-full items-center gap-3 rounded-lg px-2 py-2 text-start hover:bg-muted disabled:opacity-60"
                >
                  <Logo kind={r.kind || "claude"} />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-sm font-medium">{r.name || r.title || r.id}</span>
                    {sub ? <span className="block truncate text-xs text-muted-foreground">{sub}</span> : null}
                  </span>
                  {busy === key ? <Spinner aria-label="더하는 중" /> : null}
                </button>
              )
            })
          )}
        </div>
      </DialogContent>
    </Dialog>
  )
}
