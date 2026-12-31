import { useEffect, useRef, useState } from "react"
import type { DeviceTab } from "./bridge"

// 고른 세션의 대화: 뇌 GET /api/session?id=..&n=.. (기기 코드의 fetch 감싸기가 X-Hermes-Web: 1 을 붙임).
// 다시 받는 때 = 기기와 같음 (상태 · 메모 · 글 · 물음이 바뀌면, 일하는 중이면 5 초마다).

export const FEED_N = 20                 // 처음 · 「이전 대화 더 보기」 한 번에 늘리는 차례 수
const WORKING_MS = 5000

type FeedItem = { t?: string; final?: boolean }
type FeedTurn = { me?: string; items?: FeedItem[]; files?: string[] }
type Feed = { id?: string; feed?: FeedTurn[]; more?: boolean }

/** 화면에 그릴 차례 하나: 내 말 · 끝난 답 · 답 원문 (파일 경로 찾기용) · 일하는 중 마지막 글 */
export type Turn = { me: string; answer: string; raw: string; mid: string; files: string[] }   // files = 1.4.20 앱이 보낸 파일 (전체 경로)

const plain = (t: unknown) =>
  String(t ?? "")
    .replace(/\*\*|__|`/g, "")
    .replace(/^#{1,6}\s+/gm, "")
    .trim()

/** 기기 MUSE.turns 와 같은 모양 (피드가 비면 상태 줄의 ask · text 로). 오래된 것부터. */
export function turnsOf(feed: Feed | null, tab: DeviceTab | null): Turn[] {
  if (!tab) return []
  const F: FeedTurn[] = feed?.feed?.length
    ? feed.feed
    : tab.ask || tab.text
      ? [{ me: tab.ask, items: tab.text ? [{ t: tab.text, final: tab.state !== "working" }] : [] }]
      : []
  return F.slice()
    .reverse()
    .map((t) => {
      const its = (t.items ?? []).filter((x) => x && x.t)
      const fin = its.filter((x) => x.final)
      const mid = its.filter((x) => !x.final)
      const raw = fin.map((x) => x.t).join("\n\n")
      return {
        me: plain(t.me),
        answer: plain(raw),
        raw,
        mid: mid.length ? plain(mid[mid.length - 1].t) : "",
        files: Array.isArray(t.files) ? t.files : [],
      }
    })
}

export function useSessionFeed(tab: DeviceTab | null): {
  turns: Turn[]
  loading: boolean
  failed: boolean // 한 번도 못 읽음 (1.6.12) → retry
  retry: () => void
  more: boolean
  loadMore: () => void
} {
  const id = tab?.id ?? ""
  const [want, setWant] = useState<Record<string, number>>({})
  const n = want[id] ?? FEED_N
  const sig = tab ? [tab.state, tab.note, tab.text, tab.ask].join("|") : ""
  const working = tab?.state === "working"
  const [feeds, setFeeds] = useState<Record<string, Feed>>({})
  const [busy, setBusy] = useState("")
  const [bad, setBad] = useState("")
  const [again, setAgain] = useState(0)
  const gen = useRef(0)

  useEffect(() => {
    if (!id) return
    let live = true
    const load = async () => {
      const g = ++gen.current
      setBusy(id)
      let ok = false
      try {
        const r = await fetch("/api/session?id=" + encodeURIComponent(id) + "&n=" + n, { cache: "no-store" })
        if (r.ok) {
          const j = (await r.json()) as Feed
          ok = true
          if (live && g === gen.current) setFeeds((f) => ({ ...f, [id]: j }))
        }
      } catch {
        /* 다음 상태 변화 때 · 「다시 읽기」 때 다시 */
      }
      if (live && g === gen.current) {
        setBusy("")
        setBad(ok ? "" : id)
      }
    }
    load()
    const t = working ? window.setInterval(load, WORKING_MS) : 0
    return () => {
      live = false
      if (t) window.clearInterval(t)
    }
  }, [id, sig, working, n, again])

  const got = feeds[id]
  // 앞이 더 있고, 받은 차례가 요청만큼 찼을 때만 (뇌가 읽는 범위 끝이면 더 늘려도 같음)
  const more = !!got?.more && (got.feed?.length ?? 0) >= n
  const loadMore = () => setWant((w) => ({ ...w, [id]: n + FEED_N }))
  return { turns: turnsOf(got ?? null, tab), loading: !!id && busy === id && !got, failed: !!id && bad === id && !got, retry: () => setAgain((x) => x + 1), more, loadMore }
}
