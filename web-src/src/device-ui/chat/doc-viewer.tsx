import { useEffect, useRef, useState } from "react"
import { CircleAlertIcon, MonitorSmartphoneIcon, ZoomInIcon, ZoomOutIcon } from "lucide-react"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Spinner } from "@/components/ui/spinner"
import { device, type DocFile } from "../bridge"
import { useBackClose } from "../back-close"

// 옆 칸 파일 뷰어 = 큰 창 (폰에선 거의 전체 화면). 기기 작은 화면 대신 여기서 읽음.
// 뇌 GET /api/view 로 쪽 크기를 받고, 쪽 그림 (/api/view/page) 은 창 폭 × 화소 배율에 맞는 너비로 받아서
// 손가락으로 확대해도 글자가 보이게. − / + = 1 · 1.5 · 2 · 3 배 (옆으로 밀어 봄), 쪽 그림 두 번 누르기 = 한 단계 확대.
// 처음 크기 = 한 쪽이 다 보이게 (폰은 폭에 맞춤). 「기기에서 보기」 = 기기 화면에 열고 이 창을 닫은 뒤 기기 그림으로 내림.
// 폰 뒤로 가기 = 창 닫기 (back-close.ts).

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

const ZOOMS = [1, 1.5, 2, 3]

export function DocViewer({ sid, file, onClose }: { sid: string; file: DocFile | null; onClose: () => void }) {
  const [got, setGot] = useState<Got | null>(null)
  const [err, setErr] = useState("")
  const [hint, setHint] = useState("")
  const [again, setAgain] = useState(0)
  const [zi, setZi] = useState(0)
  const [cw, setCw] = useState(0)
  const [ch, setCh] = useState(0)
  const [at, setAt] = useState(1)
  const box = useRef<HTMLDivElement>(null)
  useBackClose(!!file, onClose)

  useEffect(() => {
    if (!file) return
    setGot(null)
    setErr("")
    setZi(0)
    setAt(1)
    let live = true
    const phone = window.matchMedia("(max-width: 767px)").matches // 폰 = HTML 을 폰 폭 종이로 다시 그림 (글이 화면 폭에 맞춰 흐름)
    fetch("/api/view?sid=" + encodeURIComponent(sid) + "&path=" + encodeURIComponent(file.path) + (phone ? "&fit=phone" : ""), { headers: { "X-Hermes-Web": "1" }, cache: "no-store" })
      .then(async (r) => {
        const j = await r.json().catch(() => null)
        if (!live) return
        if (r.ok && j?.id && Array.isArray(j.pages) && j.pages.length) setGot(j)
        else {
          setErr(String(j?.error || ERR[r.status] || "못 열었어요"))
          setHint(r.status === 404 ? "지웠거나 옮긴 파일일 수 있어요" : "PC 에서 직접 열어 주세요")
        }
      })
      .catch(() => {
        if (!live) return
        setErr("PC 와 끊겼어요")
        setHint("PC 가 켜져 있는지 봐 주세요")
      })
    return () => {
      live = false
    }
  }, [sid, file, again])

  useEffect(() => {
    const el = box.current
    if (!el) return
    const ro = new ResizeObserver(() => {
      setCw(el.clientWidth)
      setCh(el.clientHeight)
    })
    ro.observe(el)
    setCw(el.clientWidth)
    setCh(el.clientHeight)
    return () => ro.disconnect()
  }, [got])

  const z = ZOOMS[zi]
  const p0 = got?.pages[0]
  const fitW = p0 && ch ? Math.min(cw || 360, Math.floor(((ch - 8) * p0.w) / Math.max(p0.h, 1))) : cw || 360 // 한 쪽이 다 보이는 폭
  const baseW = Math.max(240, Math.min(cw || 360, fitW))
  const css = baseW * z
  const zoomTo = (n: number) => {
    const el = box.current
    const k = Math.max(0, Math.min(ZOOMS.length - 1, n))
    if (!el || k === zi) return
    const ry = el.scrollTop / Math.max(1, el.scrollHeight) // 보던 자리 유지
    setZi(k)
    requestAnimationFrame(() => (el.scrollTop = ry * el.scrollHeight))
  }
  const onScroll = () => {
    const el = box.current
    if (!el) return
    const ps = el.querySelectorAll<HTMLElement>('[data-slot="doc-page"]')
    let n = 1
    ps.forEach((p, i) => p.offsetTop - el.scrollTop <= el.clientHeight / 2 && (n = i + 1))
    setAt(n)
  }
  const toDevice = () => {
    if (!file) return
    device()?.open(sid, file.path)
    onClose()
    setTimeout(() => document.getElementById("p2-devbox")?.scrollIntoView({ behavior: "smooth", block: "center" }), 250)
  }
  return (
    <Dialog open={!!file} onOpenChange={(o) => !o && onClose()}>
      <DialogContent
        className="flex h-[92dvh] w-[min(96vw,1100px)] max-w-none flex-col gap-2 p-3 sm:max-w-none [&>[data-slot=dialog-close]]:top-1.5 [&>[data-slot=dialog-close]]:right-1.5 [&>[data-slot=dialog-close]]:size-11"
        data-slot="doc-viewer"
        finalFocus={false}
      >
        <DialogHeader className="flex-row items-center gap-1.5 pr-11">
          <div className="min-w-0 flex-1">
            <DialogTitle className="truncate">{got?.name || file?.name}</DialogTitle>
            <DialogDescription>
              {got ? `${KIND[got.kind] ?? ""} · ${at} / ${got.pages.length} 쪽${zi ? ` · ${Math.round(z * 100)}%` : ""}` : err ? "못 열었어요" : "여는 중"}
            </DialogDescription>
          </div>
          {got ? (
            <div className="flex gap-1" role="group" aria-label="확대">
              <Button variant="outline" size="icon" className="max-md:size-10" onClick={() => zoomTo(zi - 1)} disabled={!zi} aria-label="작게">
                <ZoomOutIcon aria-hidden="true" />
              </Button>
              <Button variant="outline" size="icon" className="max-md:size-10" onClick={() => zoomTo(zi + 1)} disabled={zi >= ZOOMS.length - 1} aria-label="크게">
                <ZoomInIcon aria-hidden="true" />
              </Button>
            </div>
          ) : null}
          {file ? (
            <Button variant="ghost" size="sm" className="max-md:h-10" onClick={toDevice} title="기기 화면에서 열고 이 창 닫기">
              <MonitorSmartphoneIcon aria-hidden="true" />
              <span className="max-sm:sr-only">기기에서 보기</span>
            </Button>
          ) : null}
        </DialogHeader>
        <div ref={box} className="min-h-0 flex-1 overflow-auto rounded-md bg-muted" data-slot="doc-pages" onScroll={onScroll}>
          {err ? (
            <Alert variant="destructive" className="m-3 w-auto">
              <CircleAlertIcon aria-hidden="true" />
              <AlertTitle>{err}</AlertTitle>
              <AlertDescription className="flex flex-col items-start gap-2">
                {hint}
                <Button variant="outline" size="sm" className="text-foreground max-md:h-10" onClick={() => setAgain((n) => n + 1)}>
                  다시 열기
                </Button>
              </AlertDescription>
            </Alert>
          ) : !got ? (
            <div className="flex h-full items-center justify-center">
              <Spinner aria-label="여는 중" />
            </div>
          ) : (
            <div
              className="mx-auto flex flex-col gap-2"
              style={{ width: css }}
              onDoubleClick={() => zoomTo(zi >= ZOOMS.length - 1 ? 0 : zi + 1)}
            >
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
