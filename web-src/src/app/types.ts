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
  auto_sessions?: boolean // 최근 세션 저절로 띄우기 (1.6.2)
  gemini: { on: boolean; consent: boolean; warning: string }
  fw?: { v3?: Fw | null; v1?: Fw | null }
  crash_count?: number
  update?: { current?: string; latest?: string | null; newer?: boolean }
  doctor?: { lines?: [boolean, string][] | null; at?: number | null; busy?: boolean }
  device?: boolean
  stt?: Stt // 1.3: 받아쓰기 (제미나이 API 키)
  net?: { public: boolean } // 1.6.8: 공용 네트워크 = 실물 기기가 못 붙음
  rec_watch?: { on: boolean; dir: string; err: string; last: number | null; to: string } // 1.6.7: 폰 녹음 저절로 받기
  games?: { dir: string; n: number } // 1.3: 게임 롬 폴더
  login?: SignIn | null // 1.6.14: 지금 기다리는 클로드 로그인
  tg?: TgLink | null // 1.6.0: 받은 말 연결 (null = 이 뇌엔 없음)
  mail?: MailLink | null
}

/** 앱에서 클로드 로그인 (key "" = 새 계정). url = 클로드 로그인 화면 */
export interface SignIn {
  key: string
  name: string
  url: string
}

/** 로그인 결과. same = 같은 메일을 쓰는 다른 계정 이름 */
export interface SignedIn {
  key: string
  email?: string | null
  plan?: string | null
  same?: string | null
}

/** 텔레 연결 단계: off · code (코드 기다림) · password (2 단계) · on · error. api_hash 원문은 안 옴 */
export interface TgLink {
  step: "off" | "code" | "password" | "on" | "error"
  who?: string
  error?: string
  keys?: boolean
}

export interface MailPreset {
  label: string
  imap: string
  imap_port: number
  smtp: string
  smtp_port: number
}

/** 메일 연결 (비밀번호 원문은 안 옴) */
export interface MailLink {
  on: boolean
  addr: string
  imap: string
  smtp: string
  error?: string
  presets?: Record<string, MailPreset>
}

/** 받아쓰기 키: set = 웹앱에서 넣은 키 · env = PC 환경 변수 GEMINI_API_KEY · "" = 없음 (키 원문은 안 옴) */
export interface Stt {
  key: "set" | "env" | ""
  model?: string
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
  color?: string // 세션 색 키 (bits.tsx SES_COLOR)
  hidden?: boolean // 첫 화면 목록에서 숨김 (기록 · 기기 목록은 그대로)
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
  ssid?: string // 짝 QR 에 넣은 와이파이 ("" = PC 도 이름을 못 읽음)
  svg: string
  expires_s?: number
  hint?: string
  setup?: boolean // 폰용 주소가 아직 없음
  name?: string
}
