// 뇌 웹 API 응답 모양 (계약 = tests/fixtures/web_fake.json). 없을 수 있는 값은 ? 로.

export interface Account {
  email?: string | null
  plan?: string | null
  expires?: number | null
  auth?: string | null
  dir?: string | null
}

export interface Agent {
  key: string
  kind?: string
  label: string
  name?: string
  on: boolean
  status: string // ready · logged_out · limit · missing · off
  fix?: string
  account?: Account | null
}

export interface Device {
  name: string
  added?: number
  seen?: number | null
}

export interface Fw {
  ver?: string
  size?: number
  sha256?: string
  date?: string
}

export interface WebState {
  version: string
  gate?: { host?: string; port?: number; mdns?: string }
  new_agent?: string
  agents: Agent[]
  devices: Device[]
  devices_error?: string | null
  allow_all: boolean
  gemini: { on: boolean; consent: boolean; warning: string }
  fw?: { v3?: Fw | null; v1?: Fw | null }
  crash_count?: number
  update?: { current?: string; latest?: string | null; newer?: boolean }
  doctor?: { lines?: [boolean, string][] | null; at?: number | null; busy?: boolean }
  device?: boolean
}

export interface Session {
  agent?: string
  id: string
  title?: string
  cwd?: string
  mtime?: number
  picked: boolean
  state?: string
  name?: string
}

// 가상 기기 약속 GET /api/state (기기에 보이는 세션)
export interface DevState {
  sessions?: { id: string; agent?: string; acct?: string; title?: string; state?: string }[]
}

export interface Found {
  dir: string
  label?: string
  email?: string | null
  plan?: string | null
  expires?: number | null
  added?: string | null
}

export interface QrData {
  svg: string
  expires_s?: number
  hint?: string
  name?: string
}
