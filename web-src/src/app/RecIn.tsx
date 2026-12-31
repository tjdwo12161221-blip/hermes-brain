import { useEffect, useRef, useState } from "react"
import { FolderOpenIcon, UploadIcon } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Progress } from "@/components/ui/progress"
import { Switch } from "@/components/ui/switch"
import { api, errText } from "./api"
import { SWITCH_HIT } from "./bits"
import { useBrain } from "./brain"
import { ago } from "./format"
import { Group, Head, Row } from "./More"

// 1.6.5 폰 녹음 가져오기: 다른 앱으로 녹음한 파일을 조각으로 올림 → 기기 녹음 칸 카드.
// 끊기면 붙을 때까지 다시 · 화면이 닫혔으면 같은 파일을 다시 고르면 이어서 (key 가 같음).

const PART = 2_000_000
const EXT = ".m4a,.mp3,.wav,.aac,.ogg,.opus,.oga,.webm,.flac,.amr,.3gp,.3ga,.caf,.qta,.mp4,.mov,.wma"

type Item = { name: string; pct: number; state: "wait" | "up" | "cut" | "ok" | "bad"; msg: string }

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms))

/** 파일마다 같은 값 (이름 · 크기 · 고친 때) */
function keyOf(f: File) {
  const s = f.name + "|" + f.size + "|" + f.lastModified
  return [1, 2, 3, 4]
    .map((seed) => {
      let h = Math.imul(seed, 0x9e3779b1)
      for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 0x01000193) ^ (h >>> 13)
      return (h >>> 0).toString(16).padStart(8, "0")
    })
    .join("")
}

/** 소리 길이 (초). 브라우저가 못 읽는 형식 = 0 */
function lengthOf(f: File) {
  return new Promise<number>((done) => {
    const a = document.createElement("audio")
    const url = URL.createObjectURL(f)
    const end = (n: number) => {
      window.clearTimeout(t)
      a.removeAttribute("src")
      URL.revokeObjectURL(url)
      done(n)
    }
    const t = window.setTimeout(() => end(0), 4000)
    a.preload = "metadata"
    a.onloadedmetadata = () => end(Number.isFinite(a.duration) ? a.duration : 0)
    a.onerror = () => end(0)
    a.src = url
  })
}

class Refused extends Error {}

export function RecInPane() {
  const pick = useRef<HTMLInputElement>(null)
  const alive = useRef(true)
  const [items, setItems] = useState<Item[]>([])
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    alive.current = true
    return () => {
      alive.current = false
    }
  }, [])
  useEffect(() => {
    if (!busy) return
    const f = (e: BeforeUnloadEvent) => e.preventDefault()
    window.addEventListener("beforeunload", f)
    return () => window.removeEventListener("beforeunload", f)
  }, [busy])

  async function up(f: File, set: (p: Partial<Item>) => void) {
    const dur = await lengthOf(f)
    const base = { key: keyOf(f), size: String(f.size), name: f.name, at: String(f.lastModified / 1000), dur: String(dur) }
    let off = 0
    let ask = true // 처음과 끊긴 뒤 = 어디까지 갔나부터 물음
    let wait = 1000
    let bad = 0 // PC 가 이어서 거절한 횟수 (끊김은 안 셈)
    while (alive.current) {
      try {
        const q = new URLSearchParams({ ...base, off: String(off) })
        const r = await fetch("/api/rec/file?" + q, {
          method: "POST",
          headers: { "X-Hermes-Web": "1", "Content-Type": "application/octet-stream" },
          body: ask ? new Blob([]) : f.slice(off, off + PART),
          signal: AbortSignal.timeout(60000),
        })
        const d = await r.json().catch(() => ({}))
        if (r.status >= 400 && r.status < 500) throw new Refused(d.error || "못 받는 파일이에요")
        if (!r.ok) {
          if (++bad >= 4) throw new Refused("PC 가 못 받았어요 (" + r.status + ") · PC 저장 공간을 봐 주세요 · 같은 파일을 다시 고르면 이어서 올라가요")
          throw new Error()
        }
        off = d.have
        bad = 0
        ask = false
        wait = 1000
        if (d.id) return set({ state: "ok", pct: 100, msg: "녹음 칸에 넣었어요" })
        set({ state: "up", pct: Math.floor((off / f.size) * 100), msg: "" })
      } catch (e) {
        if (e instanceof Refused) return set({ state: "bad", msg: e.message })
        set({ state: "cut", msg: "끊겼어요 · 다시 붙는 중" })
        ask = true
        await sleep(wait)
        wait = Math.min(wait * 2, 10000)
      }
    }
  }

  async function start(files: File[]) {
    if (!files.length) return
    setItems(files.map((f) => ({ name: f.name, pct: 0, state: "wait", msg: "" })))
    setBusy(true)
    let lock: WakeLockSentinel | undefined
    try {
      lock = await navigator.wakeLock?.request("screen")
    } catch {
      /* 화면 켜 두기를 못 해도 올리기는 함 */
    }
    for (let i = 0; i < files.length && alive.current; i++)
      await up(files[i], (p) => setItems((L) => L.map((x, k) => (k === i ? { ...x, ...p } : x))))
    lock?.release().catch(() => {})
    if (alive.current) setBusy(false)
  }

  const ok = items.length > 0 && items.every((x) => x.state === "ok")
  return (
    <>
      <Head title="폰 녹음 가져오기" desc="다른 앱으로 녹음한 파일을 기기 녹음 칸에 넣어요. 거기서 골라 세션에 넘깁니다" />
      <input
        ref={pick}
        type="file"
        multiple
        accept={"audio/*," + EXT}
        className="hidden"
        aria-label="녹음 파일"
        onChange={(e) => {
          const L = Array.from(e.target.files || [])
          e.target.value = ""
          start(L)
        }}
      />
      {items.length > 0 && (
        <Group>
          {items.map((x, i) => (
            <Row
              key={i}
              title={x.name}
              sub={
                x.state === "up" || x.state === "cut" ? (
                  <span className="mt-1.5 block">
                    <Progress value={x.pct} aria-label={x.name + " 올리는 중"} />
                    {x.msg && <span className="mt-1.5 block text-warning-foreground">{x.msg}</span>}
                  </span>
                ) : x.state === "bad" ? (
                  <span className="text-destructive">{x.msg}</span>
                ) : (
                  x.msg || "기다리는 중"
                )
              }
              right={x.state === "up" || x.state === "cut" ? x.pct + "%" : undefined}
            />
          ))}
        </Group>
      )}
      <div className="mx-4 mb-3 flex flex-col gap-2">
        {ok && (
          <Button size="lg" className="h-12" nativeButton={false} render={<a href="/device" />}>
            기기에서 보기
          </Button>
        )}
        <Button size="lg" variant={ok ? "outline" : "default"} className="h-12 gap-2" isLoading={busy} onClick={() => pick.current?.click()}>
          <UploadIcon />
          {items.length ? "다른 파일 고르기" : "녹음 파일 고르기"}
        </Button>
      </div>
      <p className="mx-4 mb-4 text-xs break-keep text-muted-foreground">
        {busy
          ? "다 올라갈 때까지 이 화면을 켜 두세요. 닫혔으면 같은 파일을 다시 고르면 이어서 올라가요."
          : "아이폰 음성 메모는 공유 → 파일에 저장을 먼저 하고 여기서 고르세요. 통화 · 녹음 앱 파일도 돼요."}
      </p>
      <AutoIn />
    </>
  )
}

/** 1.6.7 저절로 받기: 폰 녹음이 들어오는 PC 폴더를 지켜보다 새 파일의 사본을 저장 */
function AutoIn() {
  const { S, load } = useBrain()
  const w = S?.rec_watch
  const [dir, setDir] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState("")
  if (!w) return null
  const path = dir ?? w.dir

  async function run(what: "rec_watch" | "recs_open", body: object) {
    setBusy(true)
    setErr("")
    try {
      await api(what, body)
      if (what === "rec_watch") setDir(null)
    } catch (e) {
      setErr(errText(e))
    }
    await load()
    setBusy(false)
  }
  function flip(on: boolean) {
    if (on && !path.trim()) return setErr("폴더를 먼저 적어 주세요")
    run("rec_watch", { on, dir: path })
  }
  const bad = err || w.err

  return (
    <Group>
      <Row
        title="저절로 받기"
        sub="PC 폴더에 새 녹음이 오면 사본을 저장해요. 폰에서 지워도 남아요"
        right={<Switch checked={w.on} onCheckedChange={flip} disabled={busy} aria-label="저절로 받기" className={SWITCH_HIT} />}
      />
      {w.on ? (
        <>
          <Row title="지켜보는 폴더" sub={<span className="[overflow-wrap:anywhere]">{w.dir}</span>} />
          <Row title="저장하는 폴더" sub={<span className="[overflow-wrap:anywhere]">{w.to}</span>} />
          {w.last && <Row title="마지막으로 받음" right={ago(w.last)} />}
          <Button variant="ghost" className="h-12 w-full gap-2 rounded-none border-t text-info-foreground" onClick={() => run("recs_open", {})} disabled={busy}>
            <FolderOpenIcon />
            PC에서 저장 폴더 열기
          </Button>
        </>
      ) : (
        <div className="flex flex-col gap-2 border-t p-4">
          <Input value={path} onChange={(e) => setDir(e.target.value)} placeholder="D:\폰 녹음" aria-label="폰 녹음이 들어오는 폴더" className="h-11" />
          <p className="text-xs break-keep text-muted-foreground">Syncthing · OneDrive 같은 앱이 폰 녹음을 넣어 주는 PC 폴더예요. 켠 뒤에 오는 것부터 받고, 통화 녹음이 있으면 통화도 받아요.</p>
        </div>
      )}
      {bad && <p className="border-t px-4 py-3 text-sm text-destructive">{bad}</p>}
    </Group>
  )
}
