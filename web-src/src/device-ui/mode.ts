// /device = 기기만 (1.6.4) · /device?chat=1 = 기기 + 글로 대화하는 칸 (제어 앱 「글로 대화」)
export const CHAT = new URLSearchParams(location.search).has("chat")
