// PC · 폰 설정 따라 밝음/어둠 (.dark 를 html 에). 인라인 스크립트 없이 진입점에서 부름 (CSP).
export function followSystemTheme() {
  const mq = window.matchMedia("(prefers-color-scheme: dark)")
  const apply = () => document.documentElement.classList.toggle("dark", mq.matches)
  apply()
  mq.addEventListener("change", apply)
}
