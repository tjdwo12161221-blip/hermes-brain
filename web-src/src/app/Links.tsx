import { useEffect, useRef, useState, type ReactNode } from "react"
import { Button } from "@/components/ui/button"
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group"
import { api, errText } from "./api"
import { useBrain } from "./brain"
import { ARM_MS, Bad, Group, Head, Row } from "./More"
import type { MailLink, TgLink } from "./types"

// 1.6.0 받은 말 연결: 텔레 (사용자 계정) · 메일. 넣은 비밀 (api_hash · 비밀번호) 은 입력칸에만, 뇌도 다시 안 줌.

export function tgSub(t?: TgLink | null) {
  if (!t) return ""
  if (t.step === "on") return "연결됨" + (t.who ? " · " + t.who : "")
  if (t.step === "code") return "코드 기다림"
  if (t.step === "password") return "비밀번호 기다림"
  return t.error ? <Bad>{t.error}</Bad> : "연결 안 함"
}

export function mailSub(m?: MailLink | null) {
  if (!m) return ""
  if (m.on) return m.error ? <Bad>{m.error}</Bad> : m.addr
  return "연결 안 함"
}

/** 두 번 눌러야 되는 단추 (끊기) */
function useArm() {
  const [armed, setArmed] = useState(false)
  const t = useRef<number | undefined>(undefined)
  useEffect(() => () => window.clearTimeout(t.current), [])
  return {
    armed,
    hit() {
      if (armed) {
        setArmed(false)
        return true
      }
      setArmed(true)
      window.clearTimeout(t.current)
      t.current = window.setTimeout(() => setArmed(false), ARM_MS)
      return false
    },
  }
}

function Hint({ children }: { children: ReactNode }) {
  return <p className="mx-4 mb-4 text-xs break-keep text-muted-foreground">{children}</p>
}

// ---- 텔레그램 ----

export function TgPane() {
  const { S, load } = useBrain()
  const [err, setErr] = useState("")
  const [apiId, setApiId] = useState("")
  const [apiHash, setApiHash] = useState("")
  const [phone, setPhone] = useState("")
  const [code, setCode] = useState("")
  const [pw, setPw] = useState("")
  const [busy, setBusy] = useState(false)
  const off = useArm()
  const t = S?.tg
  if (!t) return null

  async function run(name: string, body: unknown, clear: () => void) {
    setBusy(true)
    setErr("")
    try {
      await api(name, body)
      clear()
    } catch (e) {
      setErr(errText(e))
    }
    await load()
    setBusy(false)
  }

  return (
    <>
      <Head title="텔레그램" desc="내 텔레 계정으로 받은 말을 기기에 보여요. 답장은 클로드가 준비하고 기기에서 보내요" />
      {t.step === "on" ? (
        <>
          <Group>
            <Row title="연결됨" sub={t.who || undefined} />
          </Group>
          <div className="mx-4 mb-4 flex">
            <Button
              variant={off.armed ? "destructive" : "ghost"}
              className="ml-auto h-11 text-destructive"
              isLoading={busy}
              disabled={busy}
              onClick={() => off.hit() && run("tg_off", {}, () => {})}
            >
              {off.armed ? "끊기 확인" : "끊기 · 로그아웃"}
            </Button>
          </div>
          {err && <p className="mx-4 mb-4 text-sm text-destructive">{err}</p>}
          <Hint>끊으면 이 PC 의 텔레 로그인 파일도 지워요</Hint>
        </>
      ) : t.step === "code" ? (
        <Group className="p-4">
          <Field>
            <FieldLabel htmlFor="tg-code">텔레 앱으로 온 코드</FieldLabel>
            <Input id="tg-code" className="h-11" inputMode="numeric" autoComplete="one-time-code" maxLength={8} value={code}
              onChange={(e) => setCode(e.target.value)} onKeyDown={(e) => e.key === "Enter" && code.trim() && run("tg_code", { code }, () => setCode(""))} />
          </Field>
          <div className="mt-4 flex gap-2">
            <Button variant="ghost" className="h-11" disabled={busy} onClick={() => run("tg_off", {}, () => setCode(""))}>
              처음부터
            </Button>
            <Button className="ml-auto h-11" isLoading={busy} disabled={!code.trim() || busy} onClick={() => run("tg_code", { code }, () => setCode(""))}>
              확인
            </Button>
          </div>
          {(err || t.error) && <p className="mt-3 text-sm text-destructive">{err || t.error}</p>}
        </Group>
      ) : t.step === "password" ? (
        <Group className="p-4">
          <Field>
            <FieldLabel htmlFor="tg-pw">2 단계 인증 비밀번호</FieldLabel>
            <Input id="tg-pw" className="h-11" type="password" autoComplete="off" maxLength={256} value={pw}
              onChange={(e) => setPw(e.target.value)} onKeyDown={(e) => e.key === "Enter" && pw && run("tg_pw", { pw }, () => setPw(""))} />
          </Field>
          <div className="mt-4 flex">
            <Button className="ml-auto h-11" isLoading={busy} disabled={!pw || busy} onClick={() => run("tg_pw", { pw }, () => setPw(""))}>
              확인
            </Button>
          </div>
          {(err || t.error) && <p className="mt-3 text-sm text-destructive">{err || t.error}</p>}
        </Group>
      ) : (
        <>
          <Group className="p-4">
            <FieldGroup>
              <Field>
                <FieldLabel htmlFor="tg-id">api_id</FieldLabel>
                <Input id="tg-id" className="h-11" inputMode="numeric" autoComplete="off" maxLength={12} value={apiId} onChange={(e) => setApiId(e.target.value)} />
              </Field>
              <Field>
                <FieldLabel htmlFor="tg-hash">api_hash</FieldLabel>
                <Input id="tg-hash" className="h-11" type="password" autoComplete="off" spellCheck={false} maxLength={32} value={apiHash} onChange={(e) => setApiHash(e.target.value)} />
              </Field>
              <Field>
                <FieldLabel htmlFor="tg-phone">전화번호</FieldLabel>
                <Input id="tg-phone" className="h-11" type="tel" autoComplete="off" placeholder="+82 10 …" maxLength={20} value={phone} onChange={(e) => setPhone(e.target.value)} />
              </Field>
            </FieldGroup>
            <div className="mt-4 flex">
              <Button
                className="ml-auto h-11"
                isLoading={busy}
                disabled={!apiId.trim() || !apiHash.trim() || !phone.trim() || busy}
                onClick={() => run("tg_start", { api_id: apiId, api_hash: apiHash, phone }, () => setApiHash(""))}
              >
                코드 받기
              </Button>
            </div>
            {(err || t.error) && <p className="mt-3 text-sm text-destructive">{err || t.error}</p>}
          </Group>
          <Hint>api_id · api_hash 는 my.telegram.org → API development tools 에서 각자 받아요. 이 PC 자료 폴더에만 저장해요</Hint>
        </>
      )}
    </>
  )
}

// ---- 메일 ----

const CUSTOM = "custom"

export function MailPane() {
  const { S, act, load } = useBrain()
  const [err, setErr] = useState("") // 연결 실패 까닭 = 고쳐 넣는 동안 계속 보임
  const [preset, setPreset] = useState("daum")
  const [imap, setImap] = useState("")
  const [imapPort, setImapPort] = useState("993")
  const [smtp, setSmtp] = useState("")
  const [smtpPort, setSmtpPort] = useState("465")
  const [addr, setAddr] = useState("")
  const [pw, setPw] = useState("")
  const [busy, setBusy] = useState(false)
  const off = useArm()
  const m = S?.mail
  if (!m) return null
  const presets = Object.entries(m.presets || {})

  async function connect() {
    setBusy(true)
    const body =
      preset === CUSTOM
        ? { imap, imap_port: imapPort, smtp, smtp_port: smtpPort, addr, pw }
        : { preset, addr, pw }
    setErr("")
    try {
      await api("mail_set", body)
      setPw("")
    } catch (e) {
      setErr(errText(e))
    }
    await load()
    setBusy(false)
  }

  async function disconnect() {
    if (!off.hit()) return
    setBusy(true)
    await act("mail_off", {})
    setBusy(false)
  }

  if (m.on)
    return (
      <>
        <Head title="메일" desc="받은편지함의 새 메일을 1 분마다 받아 기기에 보여요. 답장은 기기에서 보내요" />
        <Group>
          <Row title="주소" right={m.addr} />
          <Row title="받는 서버" right={m.imap} />
          <Row title="보내는 서버" right={m.smtp} />
          {m.error && <div className="border-t px-4 py-2.5 text-sm text-destructive">{m.error}</div>}
        </Group>
        <div className="mx-4 mb-4 flex">
          <Button variant={off.armed ? "destructive" : "ghost"} className="ml-auto h-11 text-destructive" isLoading={busy} disabled={busy} onClick={disconnect}>
            {off.armed ? "끊기 확인" : "끊기"}
          </Button>
        </div>
      </>
    )

  const ready = addr.trim() && pw.trim() && (preset !== CUSTOM || (imap.trim() && smtp.trim()))
  return (
    <>
      <Head title="메일" desc="받은편지함의 새 메일을 기기에 보여요. 붙인 뒤 온 메일만 받아요" />
      <Group className="p-4">
        <FieldGroup>
          <Field>
            <FieldLabel>메일</FieldLabel>
            <ToggleGroup variant="outline" value={[preset]} onValueChange={(v) => v[0] && setPreset(String(v[0]))} className="flex-wrap">
              {presets.map(([k, p]) => (
                <ToggleGroupItem key={k} value={k} className="h-11 px-3">
                  {p.label}
                </ToggleGroupItem>
              ))}
              <ToggleGroupItem value={CUSTOM} className="h-11 px-3">
                직접
              </ToggleGroupItem>
            </ToggleGroup>
          </Field>
          {preset === CUSTOM && (
            <>
              <div className="flex gap-2">
                <Field className="flex-1">
                  <FieldLabel htmlFor="mail-imap">받는 서버 (IMAP)</FieldLabel>
                  <Input id="mail-imap" className="h-11" autoComplete="off" value={imap} onChange={(e) => setImap(e.target.value)} />
                </Field>
                <Field className="w-24">
                  <FieldLabel htmlFor="mail-imap-port">포트</FieldLabel>
                  <Input id="mail-imap-port" className="h-11" inputMode="numeric" value={imapPort} onChange={(e) => setImapPort(e.target.value)} />
                </Field>
              </div>
              <div className="flex gap-2">
                <Field className="flex-1">
                  <FieldLabel htmlFor="mail-smtp">보내는 서버 (SMTP)</FieldLabel>
                  <Input id="mail-smtp" className="h-11" autoComplete="off" value={smtp} onChange={(e) => setSmtp(e.target.value)} />
                </Field>
                <Field className="w-24">
                  <FieldLabel htmlFor="mail-smtp-port">포트</FieldLabel>
                  <Input id="mail-smtp-port" className="h-11" inputMode="numeric" value={smtpPort} onChange={(e) => setSmtpPort(e.target.value)} />
                </Field>
              </div>
            </>
          )}
          <Field>
            <FieldLabel htmlFor="mail-addr">주소</FieldLabel>
            <Input id="mail-addr" className="h-11" type="email" autoComplete="off" value={addr} onChange={(e) => setAddr(e.target.value)} />
          </Field>
          <Field>
            <FieldLabel htmlFor="mail-pw">앱 비밀번호</FieldLabel>
            <Input id="mail-pw" className="h-11" type="password" autoComplete="off" maxLength={256} value={pw}
              onChange={(e) => setPw(e.target.value)} onKeyDown={(e) => e.key === "Enter" && ready && connect()} />
          </Field>
        </FieldGroup>
        <div className="mt-4 flex">
          <Button className="ml-auto h-11" isLoading={busy} disabled={!ready || busy} onClick={connect}>
            연결
          </Button>
        </div>
        {(err || m.error) && <p className="mt-3 text-sm text-destructive">{err || m.error}</p>}
      </Group>
      <Hint>메일 설정에서 IMAP 을 켜고 앱 비밀번호를 만들어 넣으세요. 비밀번호는 이 PC 자료 폴더에만 저장해요</Hint>
    </>
  )
}
