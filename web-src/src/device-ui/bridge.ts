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
}

/** 지금 칸 세션이 묻는 것 (허락 · 선택지). options 차례 = answer 의 번호. */
export type DevicePrompt = {
  sid: string
  rid: string
  kind: string // perm · ask · next
  head: string
  tool: string
  desc: string
  why: string
  options: string[]
}

/** 기기의 3 초 보내기 막대 (전환 키 · cancel() 로 취소). until = 보내는 시각 (ms). */
export type DevicePending = { sid: string; label: string; until: number }

export type DeviceSnap = {
  conn: Conn
  tabs: DeviceTab[]
  current: string // 바깥이 보는 세션 (기기가 앱 칸이면 마지막 세션) · "" = 세션 없음
  prompt: DevicePrompt | null
  pending: DevicePending | null
  talk: number // L1 · 키보드 L 을 짧게 누를 때마다 +1 (글 입력칸으로)
}

export type SendResult = { ok: boolean; error?: string } // error: empty · nosession · gone · perm

export interface HermesDevice {
  version: number
  snapshot(): DeviceSnap
  subscribe(fn: (s: DeviceSnap) => void): () => void
  select(id: string): void // 세션 id → 기기도 그 칸으로 ("" = 아무것도 안 함)
  send(text: string): SendResult
  answer(sid: string, rid: string, index: number): boolean
  cancel(): boolean
  logo(kind: string): string
}

declare global {
  interface Window {
    HermesDevice?: HermesDevice
  }
}

const EMPTY: DeviceSnap = { conn: "wait", tabs: [], current: "", prompt: null, pending: null, talk: 0 }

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
