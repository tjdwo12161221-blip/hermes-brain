import { useEffect, useRef, useState, type ReactNode } from "react"
import { Badge } from "@/components/ui/badge"

// 옆 칸 답 글 = 마크다운 일부만 살림 (기기 작은 화면은 plain 그대로): 문단 · 글머리표 · 번호 목록 · 제목 · 코드 칸 ·
// 굵게 · 코드 · 링크 (http · https 만, 새 탭) · 표 (| 칸 | 줄, 폰은 표만 옆으로 밀기) · 「▸ 요약:」 줄 = 작은 「요약」 표.
// http 아닌 링크 [이름](경로 · #세션) = 이름만. HTML 은 안 씀 (React 글자로만) → 답 속 <태그> 는 그대로 글자.

const INLINE = /(\*\*[^*\n]+\*\*|__[^_\n]+__|`[^`\n]+`|\[[^\]\n]+\]\(https?:\/\/[^\s)]+\)|\[[^\]\n]+\]\([^)\n]+\)|https?:\/\/[^\s<>()]+[^\s<>().,!?;:'"」』])/g

function Link({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a href={href} target="_blank" rel="noreferrer noopener" className="break-all text-primary underline underline-offset-2">
      {children}
    </a>
  )
}

function inline(text: string, key: string): ReactNode[] {
  const out: ReactNode[] = []
  let at = 0
  let i = 0
  for (const m of text.matchAll(INLINE)) {
    const s = m[0]
    const k = `${key}.${i++}`
    if (m.index > at) out.push(text.slice(at, m.index))
    if (s.startsWith("**") || s.startsWith("__")) out.push(<strong key={k}>{s.slice(2, -2)}</strong>)
    else if (s.startsWith("`"))
      out.push(
        <code key={k} className="rounded bg-foreground/[0.07] px-1 py-px font-mono text-[0.88em]">
          {s.slice(1, -1)}
        </code>,
      )
    else if (s.startsWith("[")) {
      const j = s.indexOf("](")
      const href = s.slice(j + 2, -1)
      out.push(
        /^https?:\/\//.test(href) ? (
          <Link key={k} href={href}>
            {s.slice(1, j)}
          </Link>
        ) : (
          <span key={k} className="font-medium">
            {s.slice(1, j)}
          </span>
        ),
      )
    } else
      out.push(
        <Link key={k} href={s}>
          {s}
        </Link>,
      )
    at = m.index + s.length
  }
  if (at < text.length) out.push(text.slice(at))
  return out
}

type List = { k: "ul" | "ol"; items: string[]; start?: number }
type Block =
  | { k: "p"; lines: string[] }
  | { k: "h"; text: string }
  | { k: "code"; text: string }
  | { k: "sum"; text: string }
  | { k: "table"; rows: string[][] }
  | List

const BULLET = /^\s*[-*•]\s+(.*)$/
const NUMBER = /^\s*(\d+)[.)]\s+(.*)$/
const SUM = /^[\s>*_-]*▸\s*요약\s*[:：]\s*(.+?)\s*$/
const ROW = /^\s*\|.*\|\s*$/
const RULE = /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/
const cells = (ln: string) =>
  ln
    .trim()
    .replace(/^\||\|$/g, "")
    .split("|")
    .map((c) => c.trim())

const isList = (b: Block | undefined): b is List => !!b && (b.k === "ul" || b.k === "ol")

function blocks(src: string): Block[] {
  const out: Block[] = []
  const lines = src.replace(/\r\n?/g, "\n").split("\n")
  for (let i = 0; i < lines.length; i++) {
    const ln = lines[i]
    if (/^\s*```/.test(ln)) {
      const code: string[] = []
      for (i++; i < lines.length && !/^\s*```/.test(lines[i]); i++) code.push(lines[i])
      out.push({ k: "code", text: code.join("\n") })
      continue
    }
    if (!ln.trim()) continue
    const sm = SUM.exec(ln)
    if (sm) {
      out.push({ k: "sum", text: sm[1] })
      continue
    }
    if (ROW.test(ln)) {
      const rows: string[][] = []
      for (; i < lines.length && ROW.test(lines[i]); i++) if (!RULE.test(lines[i])) rows.push(cells(lines[i]))
      i--
      out.push({ k: "table", rows })
      continue
    }
    const h = /^#{1,6}\s+(.*)$/.exec(ln)
    if (h) {
      out.push({ k: "h", text: h[1] })
      continue
    }
    const last = out[out.length - 1]
    const prevBlank = !(lines[i - 1] ?? "").trim()
    const b = BULLET.exec(ln)
    const n = b ? null : NUMBER.exec(ln)
    if (b || n) {
      const kind = b ? "ul" : "ol"
      const text = b ? b[1] : n![2]
      if (isList(last) && last.k === kind && !prevBlank) last.items.push(text)
      else out.push({ k: kind, items: [text], start: n ? +n[1] : undefined }) // 사이에 글이 끼어도 번호가 이어지게
      continue
    }
    // 목록 바로 아래 들여 쓴 줄 = 그 항목에 이어 붙임
    if (isList(last) && /^\s+\S/.test(ln) && !prevBlank) last.items[last.items.length - 1] += "\n" + ln.trim()
    else if (last && last.k === "p" && !prevBlank) last.lines.push(ln)
    else out.push({ k: "p", lines: [ln] })
  }
  return out
}

/** 표 = 옆으로 밀어 봄. 오른쪽에 더 있으면 끝을 흐리게 (잘린 게 아니라 더 있다는 표시). */
function Wide({ children }: { children: ReactNode }) {
  const box = useRef<HTMLDivElement>(null)
  const [more, setMore] = useState(false)
  useEffect(() => {
    const b = box.current
    if (!b) return
    const on = () => setMore(b.scrollWidth - b.scrollLeft - b.clientWidth > 4)
    on()
    const ro = new ResizeObserver(on)
    ro.observe(b)
    b.addEventListener("scroll", on, { passive: true })
    return () => {
      ro.disconnect()
      b.removeEventListener("scroll", on)
    }
  }, [])
  return (
    <div
      ref={box}
      className={"hd-noscroll -mx-1 max-w-full overflow-x-auto overscroll-x-contain" + (more ? " [mask-image:linear-gradient(to_right,black_calc(100%-36px),transparent)]" : "")}
      data-slot="table"
      data-more={more || undefined}
    >
      {children}
    </div>
  )
}

/** 답 원문 (마크다운) → 문단 · 목록 · 코드 칸. */
export function RichText({ text }: { text: string }) {
  return (
    <div className="flex flex-col gap-2" data-slot="rich-text">
      {blocks(text).map((b, i) => {
        const k = String(i)
        if (b.k === "code")
          return (
            <pre key={k} className="overflow-x-auto rounded-lg bg-foreground/[0.07] px-3 py-2 font-mono text-[13px] leading-snug whitespace-pre">
              {b.text}
            </pre>
          )
        if (b.k === "sum")
          return (
            <p key={k} className="flex items-start gap-1.5 text-[13px] leading-snug text-muted-foreground" data-slot="summary">
              <Badge variant="secondary" className="mt-px shrink-0 px-1.5">
                요약
              </Badge>
              <span>{inline(b.text, k)}</span>
            </p>
          )
        if (b.k === "table")
          return (
            <Wide key={k}>
              <table className="min-w-full border-collapse text-[13px] leading-snug">
                <tbody>
                  {b.rows.map((r, j) => (
                    <tr key={j} className={j === 0 ? "border-b border-foreground/15 font-semibold" : "border-b border-foreground/[0.07]"}>
                      {r.map((c, m) => (
                        <td key={m} className="px-2 py-1.5 align-top whitespace-nowrap first:ps-1">
                          {inline(c, `${k}.${j}.${m}`)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </Wide>
          )
        if (b.k === "h")
          return (
            <p key={k} className="font-semibold">
              {inline(b.text, k)}
            </p>
          )
        if (b.k === "p")
          return (
            <p key={k} className="whitespace-pre-wrap">
              {inline(b.lines.join("\n"), k)}
            </p>
          )
        const items = b.items.map((t, j) => (
          <li key={j} className="whitespace-pre-wrap">
            {inline(t, `${k}.${j}`)}
          </li>
        ))
        const cls = "flex flex-col gap-1 ps-5 marker:text-muted-foreground"
        return b.k === "ul" ? (
          <ul key={k} className={"list-disc " + cls}>
            {items}
          </ul>
        ) : (
          <ol key={k} start={b.start} className={"list-decimal " + cls}>
            {items}
          </ol>
        )
      })}
    </div>
  )
}

/** 답 속 「▸ 다음: …」 줄 (기기 · 아래 버튼과 같은 내용, 지난 답이면 이미 지나간 후보) 을 뗌. */
export function dropNext(text: string): string {
  return text.replace(/^[ \t]*▸\s*다음\s*[:：][^\n]*\n?/gm, "").replace(/\s+$/, "")
}
