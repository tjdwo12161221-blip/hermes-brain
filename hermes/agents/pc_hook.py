"""PC 클로드 앱에 열린 세션에 기기 말 넣기 (1.4.14, 갈라짐 막기).

고른 PC 세션에 뇌가 claude -p <말> --resume <sid> 로 넣으면, 그 세션이 PC 클로드 앱에도 열려 있을 때 같은 기록 파일이
두 갈래가 됨 (앱 · 폰 원격 화면은 자기 갈래만, 뇌 화면은 파일의 최신 갈래를 봄 → 서로 다른 대화).
이 PC 에 Hermes 훅 관제탑이 있으면 (앱 세션의 Stop 훅이 차례 끝마다 뒤에서 기기 답을 기다림) 그 세션 훅이 기다리는 중일 때
관제탑 /api/tell 로 말을 넘김 → 훅이 앱 세션을 그대로 깨워 「[Hermes 기기] … 답: <말>」 로 들어감, 갈라지지 않음.
관제탑이 없거나 (보통 PC) 그 세션 훅이 안 기다리면 (앱에 안 열림 · 일하는 중 · 질문 중) False → 원래 길 (claude -p).
주소 = 환경 HERMES_HOOK_URL (기본 http://127.0.0.1:8791), 이 PC 안 (127.0.0.1 · localhost) 만.
"""
import json
import logging
import os
import urllib.parse
import urllib.request

log = logging.getLogger("hermes.pc_hook")
URL = "http://127.0.0.1:8791"
TIMEOUT = 2


def base_url():
    u = (os.environ.get("HERMES_HOOK_URL") or URL).strip().rstrip("/")
    return u if urllib.parse.urlsplit(u).hostname in ("127.0.0.1", "localhost") else None


def _call(url, body=None, timeout=TIMEOUT):
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method="POST" if data is not None else "GET",
                                 headers={"Content-Type": "application/json"} if data is not None else {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def tell(sid, text):
    """그 세션의 Stop 훅이 기기 답을 기다리면 관제탑에 말을 넘기고 True (앱 세션이 깨어남). 아니면 False."""
    base = base_url()
    if not base or not sid or not text:
        return False
    try:
        st = _call(base + "/api/state")
        s = next((x for x in st.get("sessions") or [] if isinstance(x, dict) and x.get("id") == sid), None)
        r = (s or {}).get("req") or {}
        if r.get("kind") != "next" or r.get("status") != "open":
            return False
        res = _call(base + "/api/tell", {"sid": sid, "text": text})
    except Exception as e:                                   # 관제탑 없음 · 꺼짐 · 모양 다름 = 원래 길
        log.debug("관제탑 안 됨 %s", type(e).__name__)
        return False
    if res.get("ok") and res.get("how") in ("sent", "queued"):   # queued = 그새 앱에서 일을 시작 → 차례 끝에 훅이 넣음
        log.info("PC 앱 세션에 훅으로 넣었어요 (%s) %s", res.get("how"), sid[:8])
        return True
    return False
