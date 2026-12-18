# web-src — PC 웹앱 · 가상 기기 바깥 화면 (React + shadcn)

사용자 PC 에는 node 가 없습니다. 여기서 빌드한 결과만 `hermes/web/` 에 커밋합니다.

    npm ci
    npm run build        # → hermes/web/app.js · app.css · device-ui.js · device-ui.css

- 진입점: `src/app/main.tsx` (컨트롤 앱) · `src/device-ui/main.tsx` (가상 기기 바깥)
- 부품: `src/components/ui` (shadcn). 색 = PC · 폰 설정 따라 (`src/lib/theme.ts`)
- 뇌 CSP = `'self'` 만: 런타임 `<style>` 주입 · 인라인 스크립트 · 바깥 글꼴 금지. 확인 = `py tools/check_web.py --out <폴더>`
- shadcn.io 무료 부품: `.shadcnio` 에 설치 명령을 붙여 넣고 `node scripts/link-shadcnio.mjs` (토큰은 `.env.local` 에만, 커밋 안 됨)
