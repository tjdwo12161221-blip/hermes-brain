import { useEffect, useRef, useState } from "react"
import { CircleAlertIcon, MonitorSmartphoneIcon, ZoomInIcon, ZoomOutIcon } from "lucide-react"
import { Alert, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Spinner } from "@/components/ui/spinner"
import { device, type DocFile } from "../bridge"

// 옆 칸 파일 뷰어 = 큰 창 (폰에선 거의 전체 화면). 기기 작은 화면 대신 여기서 읽음.
// 뇌 GET /api/view 로 쪽 크기를 받고, 쪽 그림 (/api/view/page) 은 창 폭 × 화소 배율에 맞는 너비로 받아서
// 손가락으로 확대해도 글자가 보이게. 「크게」 = 2 배 (옆으로 밀어 봄). 「기기 화면」 = 예전처럼 기기에 열기.

type Page = { w: number; h: number }
type Got = { id: string; name: string; kind: string; pages: Page[] }

const WIDTHS = [360, 720, 1080, 1440, 2160] // 뇌 viewer.py 와 같게
const MAX_PX = 3 * 2160 * 2160
const KIND: Record<string, string> = { pdf: "PDF", html: "HTML", img: "그림" }
const ERR: Record<number, string> = { 404: "답에 나온 파일이 아니거나 없음", 413: "파일이 너무 큼", 415: "볼 수 없는 종류", 503: "그리기 실패" }

function pickW(css: number, pg: Page, img: boolean) {
  let want = Math.ceil(css * Math.min(3, window.devicePixelRatio || 1))
  if (img) want = Math.min(want, pg.w) // 그림은 원본보다 크게 받지 않음
  const ok = WIDTHS.filter((w) => (w * w * pg.h) / Math.max(pg.w, 1) <= MAX_PX)
  const L = ok.length ? ok : [WIDTHS[0]]
  return L.find((w) => w >= want) ?? L[L.length - 1]
}

/** 쪽 하나: 화면 가까이 오면 fetch (뇌 /api 는 X-Hermes-Web 머리말이 있어야 해서 img src 로 바로 못 받음) → blob 주소. */
function PageImg({ src, pg, n }: { src: string; pg: Page; n: number }) {
  const ref = useRef<HTMLDivElement>(null)
  const [near, setNear] = useState(n <= 2)
  const [url, setUrl] = useState("")
  const [bad, setBad] = useState(false)
  useEffect(() => {
    const el = ref.current
    if (near || !el) return
    const io = new IntersectionObserver((es) => es.some((e) => e.isIntersecting) && setNear(true), { rootMargin: "1200px" })
    io.observe(el)
    return () => io.disconnect()
  }, [near])
  useEffect(() => {
    if (!near) return
    let live = true
    let made = ""
    setBad(false)
    fetch(src, { headers: { "X-Hermes-Web": "1" }, cache: "no-store" })
      .then((r) => (r.ok ? r.blob() : Promise.reject(r.status)))
      .then((b) => {
        if (!live) return
        made = URL.createObjectURL(b)
        setUrl(made)
      })
      .catch(() => live && setBad(true))
    return () => {
      live = false
      if (made) URL.revokeObjectURL(made)
    }
  }, [src, near])
  return (
    <div ref={ref} className="relative w-full bg-white" style={{ aspectRatio: `${pg.w} / ${pg.h}` }} data-slot="doc-page">
      {url ? (
        <img src={url} alt={`${n} 쪽`} className="block h-full w-full" draggable={false} />
      ) : bad ? (
        <span className="absolute inset-0 flex items-center justify-center text-sm text-muted-foreground">{n} 쪽을 못 그렸어요</span>
      ) : (
        <Spinner className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2" aria-label="그리는 중" />
      )}
    </div>
  )
}

export function DocViewer({ sid, file, onClose }: { sid: string; file: DocFile | null; onClose: () => void }) {
  const [got, setGot] = useState<Got | null>(null)
  const [err, setErr] = useState("")
  const [big, setBig] = useState(false)
  const [cw, setCw] = useState(0)
  const box = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!file) return
    setGot(null)
    setErr("")
    setBig(false)
    let live = true
    fetch("/api/view?sid=" + encodeURIComponent(sid) + "&path=" + encodeURIComponent(file.path), { headers: { "X-Hermes-Web": "1" }, cache: "no-store" })
      .then(async (r) => {
        const j = await r.json().catch(() => null)
        if (!live) return
        if (r.ok && j?.id && Array.isArray(j.pages) && j.pages.length) setGot(j)
        else setErr(String(j?.error || ERR[r.status] || "못 열었어요"))
      })
      .catch(() => live && setErr("뇌에 못 붙음"))
    return () => {
      live = false
    }
  }, [sid, file])

  useEffect(() => {
    const el = box.current
    if (!el) return
    const ro = new ResizeObserver(() => setCw(el.clientWidth))
    ro.observe(el)
    setCw(el.clientWidth)
    return () => ro.disconnect()
  }, [got])

  const css = (cw || 360) * (big ? 2 : 1)
  return (
    <Dialog open={!!file} onOpenChange={(o) => !o && onClose()}>
      <DialogContent
        className="flex h-[92dvh] w-[min(96vw,1100px)] max-w-none flex-col gap-2 p-3 sm:max-w-none"
        data-slot="doc-viewer"
      >
        <DialogHeader className="flex-row items-center gap-2 pr-8">
          <div className="min-w-0 flex-1">
            <DialogTitle className="truncate">{got?.name || file?.name}</DialogTitle>
            <DialogDescription>
              {got ? `${KIND[got.kind] ?? ""} · ${got.pages.length} 쪽 · 두 손가락으로 확대` : err ? "못 열었어요" : "여는 중"}
            </DialogDescription>
          </div>
          {got ? (
            <Button variant="outline" size="sm" onClick={() => setBig((b) => !b)} aria-pressed={big}>
              {big ? <ZoomOutIcon aria-hidden="true" /> : <ZoomInIcon aria-hidden="true" />}
              {big ? "원래대로" : "크게"}
            </Button>
          ) : null}
          {file ? (
            <Button variant="ghost" size="sm" onClick={() => device()?.open(sid, file.path)} title="기기 화면에서 열기">
              <MonitorSmartphoneIcon aria-hidden="true" />
              <span className="max-sm:sr-only">기기 화면</span>
            </Button>
          ) : null}
        </DialogHeader>
        <div ref={box} className="min-h-0 flex-1 overflow-auto rounded-md bg-muted" data-slot="doc-pages">
          {err ? (
            <Alert variant="destructive" className="m-3 w-auto">
              <CircleAlertIcon aria-hidden="true" />
              <AlertTitle>{err}</AlertTitle>
            </Alert>
          ) : !got ? (
            <div className="flex h-full items-center justify-center">
              <Spinner aria-label="여는 중" />
            </div>
          ) : (
            <div className="flex flex-col gap-2" style={{ width: big ? "200%" : "100%" }}>
              {got.pages.map((pg, i) => (
                <PageImg key={i} n={i + 1} pg={pg} src={`/api/view/page?id=${encodeURIComponent(got.id)}&n=${i + 1}&w=${pickW(css, pg, got.kind === "img")}`} />
              ))}
            </div>
          )}
        </div>
      </DialogContent>
    </Dialog>
  )
}
