import { useSyncExternalStore } from "react"

// 기기 코드 (hermes/web/device.js, tools/build_device.py 가 만듦) 가 여는 다리 window.HermesDevice 의 모양.
// 기기 화면 동작은 기기 코드가 그대로 하고, 여기는 보고 · 부르기만.

export type Conn = "wait" | "on" | "off"

/** 기기의 세션 칸 하나 (= 뇌 세션). 앱 칸 (녹음 · 게임 · 카메라 · 갤러리 · 설정) 은 목록에 없음. */
export type DeviceTab = {
  id: string
  title: string
  kind: string // 에이전트 (claude · gemini …)
  acct: string // 계정 이름 (없으면 "")
  state: string // working · question · done · stalled · ""
  note: string
  text: string
  ask: string
  unseen: boolean
  since: number | null // 일하는 중이면 지금 차례가 몇 초째인지 (뇌가 준 값, 받은 때 기준)
  stopping: boolean // 멈추기를 보냈고 아직 일하는 중
  fails: DeviceFail[] // 끝내 못 들어간 말 (1.6.12: 뇌가 다시 켜짐 · PC 앱에 못 넣음, 하루 동안)
}

export type DeviceFail = { mid: string; text: string; why: string }

/** 지금 칸 세션이 묻는 것 (허락 · 선택지). options 차례 = answer 의 번호. */
export type DevicePrompt = {
  sid: string
  rid: string
  kind: string // perm · ask · next
  head: string
  tool: string
  desc: string
  why: string
  what?: string[] // 허락 물음의 바뀔 내용 (1.4.23): 첫 줄 요약 · "− " 지운 줄 · "+ " 더한 줄
  options: string[]
  descs: string[] // 보기마다 설명 (없으면 "")
  acts: string[] // 보기마다 할 일 (opt · multiDone · text · allow …)
  danger?: boolean // 위험한 명령 = 허용은 기기에서만 (1.5 초 길게)
  review?: boolean // 질문 여럿에 다 답함 (1.6.15) = 고른 답 확인: 줄 「이름 · 답」 (edit = 고치기) + 보내기 (sendAll)
}

/** 못 보낸 글 · 취소한 글 = 글 칸으로 돌려줌 (n = 몇 번째 · why = 까닭, 취소면 "") */
export type DeviceBack = { n: number; sid: string; text: string; why: string }

/** 답 속 파일 (AI 답의 Windows 경로 중 PDF · HTML · 그림). path = 답 원문 글자 그대로. */
export type DocFile = { path: string; name: string; kind: "pdf" | "html" | "img" }

/** 기기 화면에 열린 파일 뷰어 (뇌가 그린 쪽 그림을 받아 보여 줌). state: load = 그리는 중 · ok · err */
export type DeviceView = {
  sid: string
  path: string
  name: string
  state: "load" | "ok" | "err"
  error: string
  page: number
  pages: number
}

/** 기기의 3 초 보내기 막대 (아래 키 · cancel() 로 취소). until = 보내는 시각 (ms). */
export type DevicePending = { sid: string; label: string; until: number; stop?: boolean }

export type DeviceSnap = {
  conn: Conn
  tabs: DeviceTab[]
  current: string // 바깥이 보는 세션 (기기가 앱 칸이면 마지막 세션) · "" = 세션 없음
  prompt: DevicePrompt | null
  pending: DevicePending | null
  talk: number // L1 · 키보드 L 을 짧게 누를 때마다 +1 (글 입력칸으로)
  back: DeviceBack | null
  kept: number // 끊겨서 쌓아 둔 말 수 (다시 붙으면 저절로 보냄)
  view: DeviceView | null
  meet: DeviceMeet | null
  accts: DeviceAcct[] // 옆 칸 「새 세션」 에서 고를 AI · 계정 (쓸 수 있는 것만) · def = 기본
}

/** 회의 녹음 (1.6.3): on = 담기는 중 · bad = 소리가 안 담김 · cut = 화면이 닫혀 끊긴 녹음이 있음 */
export type DeviceMeet = { state: "on" | "bad" | "cut"; clock: string; say: string }

export type DeviceAcct = { key: string; kind: string; label: string; def: boolean }

export type SendResult = { ok: boolean; error?: string } // error: empty · nosession · gone · perm

export interface HermesDevice {
  version: number
  snapshot(): DeviceSnap
  subscribe(fn: (s: DeviceSnap) => void): () => void
  select(id: string): void // 세션 id → 기기도 그 칸으로 ("" = 아무것도 안 함)
  send(text: string): SendResult
  answer(sid: string, rid: string, index: number): boolean
  cancel(): boolean
  flush(): boolean // 3 초 막대를 기다리지 않고 지금 보냄 (1.4.18)
  stop(): boolean // 지금 세션 멈추기 (기기 길게 누르기와 같은 길 = 3 초 보내기 막대)
  logo(kind: string): string
  files(text: string): DocFile[] // 답 원문 → 파일 (기기 세션 칸과 같은 규칙)
  meet(act: "go" | "end" | "show" | "stay"): void // 끊긴 녹음 이어서 · 끝내기 · 녹음 화면 보기
  open(sid: string, path: string): boolean // 기기 화면에 뷰어 열기 (그 세션 칸으로 가서)
  drop(sid: string, mid: string): void // 못 넣은 말 치우기
}

declare global {
  interface Window {
    HermesDevice?: HermesDevice
  }
}

const EMPTY: DeviceSnap = { conn: "wait", tabs: [], current: "", prompt: null, pending: null, talk: 0, back: null, kept: 0, view: null, meet: null, accts: [] }

export function device(): HermesDevice | null {
  return window.HermesDevice ?? null
}

function subscribe(fn: () => void) {
  let off: (() => void) | null = null
  const hook = () => {
    const d = device()
    if (!d || off) return
    off = d.subscribe(fn)
    fn()
  }
  hook()
  window.addEventListener("hermesdevice", hook)
  return () => {
    window.removeEventListener("hermesdevice", hook)
    off?.()
  }
}

function snapshot(): DeviceSnap {
  return device()?.snapshot() ?? EMPTY
}

export function useDevice(): DeviceSnap {
  return useSyncExternalStore(subscribe, snapshot, snapshot)
}

export function currentTab(s: DeviceSnap): DeviceTab | null {
  return s.current ? s.tabs.find((t) => t.id === s.current) ?? null : null
}
