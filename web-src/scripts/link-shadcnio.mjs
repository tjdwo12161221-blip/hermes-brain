// shadcn.io 무료 부품 토큰 연결: .shadcnio 에 붙여 넣은 설치 명령 한 줄 → 토큰만 .env.local 로,
// components.json 레지스트리 @shadcnio 에 ${SHADCNIO_TOKEN} 으로 연결. 토큰 원문은 화면에 안 찍음.
import fs from "node:fs"
import path from "node:path"
import { fileURLToPath } from "node:url"

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..")
const src = path.join(root, ".shadcnio"), envf = path.join(root, ".env.local"), cj = path.join(root, "components.json")
const mask = (s) => s.replace(/[A-Za-z0-9_\-]{16,}/g, (m) => `<${m.length}자>`)

const lines = fs.existsSync(src) ? fs.readFileSync(src, "utf8").split(/\r?\n/).filter((l) => !l.trim().startsWith("#")) : []
const m = lines.join(" ").match(/https:\/\/(?:www\.)?shadcn\.io\/[^\s"'`]+/)
if (!m) { console.log("명령을 못 찾음: .shadcnio 에 사이트가 준 설치 명령 한 줄을 붙여 넣고 저장하세요"); process.exit(1) }
const u = new URL(m[0])
let token = null, reg = null
for (const [k, v] of u.searchParams) {
  if (v.length >= 16) { token = v; u.searchParams.delete(k); reg = { param: k }; break }
}
const segs = u.pathname.split("/")
if (!token) {                                    // 주소 길 안에 든 경우
  const i = segs.findIndex((s) => s.length >= 24 && /^[A-Za-z0-9_\-]+$/.test(s))
  if (i >= 0) { token = segs[i]; segs[i] = "${SHADCNIO_TOKEN}"; reg = { path: true } }
}
if (!token) { console.log("토큰 모양을 못 찾음. 명령 모양:", mask(m[0])); process.exit(1) }
const last = segs.length - 1
segs[last] = segs[last].replace(/^[^/]+?\.json$/, "{name}.json")
const url = u.origin + segs.join("/") + (u.search || "")
const entry = reg.param ? { url, params: { [reg.param]: "${SHADCNIO_TOKEN}" } } : { url }
fs.writeFileSync(envf, `SHADCNIO_TOKEN=${token}\n`, { encoding: "utf8" })
const conf = JSON.parse(fs.readFileSync(cj, "utf8"))
conf.registries = { ...(conf.registries || {}), "@shadcnio": entry }
fs.writeFileSync(cj, JSON.stringify(conf, null, 2) + "\n")
fs.writeFileSync(src, "# 옮김 완료 (토큰은 .env.local 에만)\n")
console.log("연결됨. 명령 모양:", mask(m[0]))
console.log("레지스트리:", JSON.stringify(entry))
console.log("토큰 길이:", token.length, "· .env.local 에 저장 · .shadcnio 비움")
