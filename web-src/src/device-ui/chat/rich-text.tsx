import type { ReactNode } from "react"

// 옆 칸 답 글 = 마크다운 일부만 살림 (기기 작은 화면은 plain 그대로): 문단 · 글머리표 · 번호 목록 · 제목 · 코드 칸 ·
// 굵게 · 코드 · 링크 (http · https 만, 새 탭). HTML 은 안 씀 (React 글자로만) → 답 속 <태그> 는 그대로 글자.

const INLINE = /(\*\*[^*\n]+\*\*|__[^_\n]+__|`[^`\n]+`|\[[^\]\n]+\]\(https?:\/\/[^\s)]+\)|https?:\/\/[^\s<>()]+[^\s<>().,!?;:'"」』])/g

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
      out.push(
        <Link key={k} href={s.slice(j + 2, -1)}>
          {s.slice(1, j)}
        </Link>,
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

type List = { k: "ul" | "ol"; items: string[] }
type Block = { k: "p"; lines: string[] } | { k: "h"; text: string } | { k: "code"; text: string } | List

const BULLET = /^\s*[-*•]\s+(.*)$/
const NUMBER = /^\s*\d+[.)]\s+(.*)$/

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
      const text = (b ?? n)![1]
      if (isList(last) && last.k === kind && !prevBlank) last.items.push(text)
      else out.push({ k: kind, items: [text] })
      continue
    }
    // 목록 바로 아래 들여 쓴 줄 = 그 항목에 이어 붙임
    if (isList(last) && /^\s+\S/.test(ln) && !prevBlank) last.items[last.items.length - 1] += "\n" + ln.trim()
    else if (last && last.k === "p" && !prevBlank) last.lines.push(ln)
    else out.push({ k: "p", lines: [ln] })
  }
  return out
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
          <ol key={k} className={"list-decimal " + cls}>
            {items}
          </ol>
        )
      })}
    </div>
  )
}

/** 답 끝 「▸ 다음: …」 줄 (아래 버튼과 같은 내용) 을 뗌. */
export function dropNext(text: string): string {
  return text.replace(/\n*[ \t]*▸\s*다음\s*:[^\n]*\s*$/, "")
}
