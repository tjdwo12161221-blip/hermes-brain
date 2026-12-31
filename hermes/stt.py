"""받아쓰기 (1.3): 제미나이 API 로 가상 기기 말하기 (/api/voice) · 회의 녹음 실시간 자막 → 글.
1.6.0: 회의 녹음이 끝난 뒤 받아쓰기 · 요약은 뺌 (녹음 파일을 세션에 넘기면 세션이 함).

키 = 자료 폴더 stt.key (웹앱 설정에서 넣음, web.key 처럼 이 윈도우 계정 폴더 안) → 없으면 환경 변수 GEMINI_API_KEY.
키는 머리말 x-goog-api-key 로만 보냄 (주소 · 로그 · 응답 · 오류 글에 안 남김).
모델 = 설정 stt_model (기본 gemini-flash-latest). generativelanguage v1beta models/<모델>:generateContent.
입력 = PCM16 · 16 kHz · 모노 → WAV 로 감싸 inline_data audio/wav.
실시간 자막 (1.4.23) = live(): 회의 녹음 조각 몇 초를 한국어로 (다른 말은 번역), 시간 상한 짧게 · 다시 안 함.
헛말 막기 (1.6.2): 제미나이는 말소리가 없어도 그럴듯한 말을 지어냄 → speech() 로 소리 크기를 먼저 보고 없으면 안 보냄,
보낸 뒤에도 말이 없다고 하면 (NONE) 빈 글.
받아 적은 글은 로그에 안 남김 (길이 · 시간만). urllib 만 씀 (새 의존 없음). 시험은 HTTP 를 바꿔 끼움 (네트워크 안 씀).
"""
import array
import base64
import http.client
import io
import json
import logging
import os
import re
import time
import wave

from . import config

log = logging.getLogger("hermes.stt")
API = "https://generativelanguage.googleapis.com/v1beta/models/"
MODEL = "gemini-flash-latest"
MODEL_RE = re.compile(r"^[A-Za-z0-9._\-]{1,64}$")
KEY_RE = re.compile(r"^[A-Za-z0-9._\-]{20,200}$")   # 새 키 (AQ. 로 시작) 엔 점이 있음
RATE = 16000                        # 표본율 (PCM16 · 모노 → 1 초 = 32,000 바이트)
BPS = RATE * 2
SHORT_S = 0.3                       # 이보다 짧으면 실수로 누른 것 = 빈 글
TIMEOUT_S = 180
CHECK_S = 20
RETRY = (429, 500, 502, 503, 504)
NO_KEY = "받아쓰기 키가 없어요 · PC 웹앱 「받아쓰기」 에서 넣어 주세요"
NO_NET = "인터넷이 끊겨 받아쓰기를 못 했어요 · 다시 말해 주세요"
QUICK_S = 20                        # 이 안에 끊긴 것만 한 번 더 (오래 기다린 끝이면 바로 알림)

LIVE_TIMEOUT_S = 30
LIVE_X_N = 200                      # 자막 한 줄 글자 수 상한
LIVE_PROMPT = ("회의 녹음의 몇 초짜리 조각이다. 들린 말을 한국어 글로만 적어 그 글만 출력하세요. "
               "한국어로 한 말은 들린 그대로 받아 적고, 다른 언어 (러시아어 · 영어 등) 로 한 말은 자연스러운 한국어로 "
               "번역해서 적으세요 (원문은 쓰지 말 것). 말 한 마디가 끝날 때마다 줄을 바꾸고, 시각 · 화자 · 설명 · 따옴표는 "
               "쓰지 마세요. 앞뒤가 잘린 말은 들린 만큼만. 사람 말소리가 없으면 (잡음 · 딸깍 소리 · 음악뿐이면) "
               "지어내지 말고 정확히 [없음] 만 출력하세요.")
LIVE_PREV = "\n바로 앞 자막 (이어지는 말 참고만, 다시 쓰지 말 것):\n"
VOICE_PROMPT = ("짧은 한국어 음성이다. 들린 말을 그대로 받아 적어 그 글만 출력하세요 (설명 · 따옴표 없이). "
                "영어 낱말은 들린 그대로. 사람 말소리가 없으면 (잡음 · 딸깍 소리 · 음악뿐이면) 지어내지 말고 정확히 [없음] 만 출력하세요.")
NONE = "[없음]"


class SttError(Exception):
    """사용자에게 보여 줄 짧은 오류 (키 · 받아 적은 글 없음). code = 웹 응답 코드."""

    def __init__(self, msg, code=502):
        super().__init__(msg)
        self.code = code


def _http(method, url, headers, data, timeout):
    """요청 하나 → (상태 코드, 몸통 바이트). 시험은 HTTP 를 바꿔 끼움."""
    import urllib.error
    import urllib.request
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        with e:
            return e.code, e.read()


HTTP = _http
SLEEP = time.sleep


# ---- 키 · 모델 ----

def key_path():
    return config.data_dir() / "stt.key"


def key():
    """(키, 어디서) — "set" = 자료 폴더 stt.key · "env" = 환경 변수 GEMINI_API_KEY · ("", "") = 없음."""
    try:
        k = key_path().read_text(encoding="utf-8").strip()
    except OSError:
        k = ""
    if KEY_RE.match(k):
        return k, "set"
    k = (os.environ.get("GEMINI_API_KEY") or "").strip()
    return (k, "env") if KEY_RE.match(k) else ("", "")


def save_key(k):
    """웹앱 설정: 키 저장 ("" = 지움). 모양 (영숫자 · - _ . 20~200 자) 이 틀리면 ValueError."""
    if k == "":
        key_path().unlink(missing_ok=True)
        return
    if not isinstance(k, str) or not KEY_RE.match(k):
        raise ValueError("키 모양")
    config.write_atomic(key_path(), k)


def model(cfg):
    m = str(cfg.get("stt_model") or "")
    return m if MODEL_RE.match(m) else MODEL


def state(cfg):
    """웹앱 화면용 (키 원문 없음)."""
    return {"key": key()[1], "model": model(cfg)}


# ---- 소리 ----

def wav(pcm):
    """PCM16 · 16 kHz · 모노 → WAV 바이트."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm)
    return buf.getvalue()


FRAME = RATE // 50                  # 20 ms
LOUD_MIN = 60                       # 이 크기 (16 비트 RMS) 아래는 사실상 무음
LOUD_X = 1.7                        # 바닥 소리의 몇 배부터 말로 볼까 (고른 잡음은 1.2 배를 안 넘음)
LOUD_FRAMES = 5                     # 그런 조각이 0.1 초는 있어야 (딸깍 한 번은 말이 아님)


def speech(pcm):
    """사람 말이 있을 법한 소리인가: 바닥 소리보다 뚜렷이 큰 20 ms 조각이 0.1 초 이상. 애매하면 참 (말을 버리지 않게)."""
    a = array.array("h", pcm[:len(pcm) // 2 * 2])
    fr = []
    for i in range(0, len(a) - FRAME + 1, FRAME):
        x = a[i:i + FRAME]
        m = sum(x) / FRAME
        fr.append(max(0.0, sum(v * v for v in x) / FRAME - m * m) ** 0.5)   # 치우침 (DC) 뺀 크기
    if not fr:
        return False
    floor = sorted(fr)[len(fr) // 5]
    need = max(LOUD_MIN, floor * LOUD_X)
    return sum(v >= need for v in fr) >= LOUD_FRAMES


def louder(pcm):
    """작게 들어온 소리 키우기 (12 배까지, 이미 크면 그대로). 작은 말은 제미나이가 딴말로 받아 적음."""
    a = array.array("h", pcm[:len(pcm) // 2 * 2])
    if not a:
        return pcm
    p = sorted(abs(v) for v in a[::8])
    k = min(12.0, 16000 / (p[int((len(p) - 1) * .995)] or 1))
    if k <= 1.3:
        return pcm
    return array.array("h", [max(-32768, min(32767, int(v * k))) for v in a]).tobytes()


def fmt_ts(s):
    s = int(s)
    return "%d:%02d:%02d" % (s // 3600, s % 3600 // 60, s % 60) if s >= 3600 else "%02d:%02d" % (s // 60, s % 60)


# ---- 제미나이 ----

def _why(code, raw, k):
    """오류 답 → 짧은 글 (제미나이 오류 글 앞부분, 혹시 키가 들어 있으면 가림)."""
    msg = ""
    try:
        msg = str((json.loads(raw or b"{}").get("error") or {}).get("message") or "")
    except (ValueError, AttributeError):
        pass
    msg = " ".join(msg.replace(k, "***").split())[:120] if k else ""
    low, tail = msg.lower(), "(HTTP %d%s)" % (code, ": " + msg if msg else "")
    if code == 429:
        if "credit" in low or "billing" in low:
            return "제미나이 크레딧이 떨어졌어요 · AI Studio 에서 충전해 주세요 " + tail
        return "받아쓰기 한도를 다 썼어요 · 잠시 뒤 다시 하거나 글로 적어 주세요 " + tail
    if code in (401, 403) or "api key" in low:
        return "제미나이 키가 안 맞아요 · PC 웹앱 「받아쓰기」 에서 다시 넣어 주세요 " + tail
    if code == 404:
        return "받아쓰기 모델을 못 찾았어요 " + tail
    if code >= 500:
        return "제미나이가 지금 바빠요 · 잠시 뒤 다시 해 주세요 " + tail
    return "제미나이 오류 " + tail


def _text(raw):
    """generateContent 답 → 글 (생각 조각은 뺌). 거부 = SttError."""
    try:
        d = json.loads(raw)
    except ValueError:
        raise SttError("제미나이 답을 못 읽었어요")
    cands = d.get("candidates") or [] if isinstance(d, dict) else []
    if not cands:
        block = (d.get("promptFeedback") or {}).get("blockReason") if isinstance(d, dict) else None
        if block:
            raise SttError("제미나이가 거부했어요 (%s)" % str(block)[:40])
        return ""
    c = cands[0] if isinstance(cands[0], dict) else {}
    parts = (c.get("content") or {}).get("parts") or []
    text = "".join(str(p.get("text") or "") for p in parts if isinstance(p, dict) and not p.get("thought")).strip()
    why = c.get("finishReason")
    if not text and why not in (None, "STOP", "MAX_TOKENS"):
        raise SttError("제미나이가 받아 적지 않았어요 (%s)" % str(why)[:40])
    return text


def _ask(parts, cfg, tries=1, timeout=TIMEOUT_S):
    """generateContent 한 번 (429 · 5xx · 끊김은 tries 번까지) → 글."""
    k, _ = key()
    if not k:
        raise SttError(NO_KEY, 409)
    body = {"contents": [{"role": "user", "parts": parts}], "generationConfig": {"temperature": 0}}   # 0 = 지어내기 줄임
    url = API + model(cfg) + ":generateContent"
    data = json.dumps(body).encode("utf-8")
    err, t0 = None, time.monotonic()
    for i in range(tries):
        if i:
            if time.monotonic() - t0 > QUICK_S:
                break
            SLEEP(2 * i)
        try:
            code, raw = HTTP("POST", url, {"Content-Type": "application/json", "x-goog-api-key": k}, data, timeout)
        except (OSError, http.client.HTTPException) as e:     # URLError · 시간 초과도 OSError
            log.warning("제미나이에 못 닿음 %s", type(e).__name__)
            err = SttError(NO_NET)
            continue
        if code == 200:
            return _text(raw)
        err = SttError(_why(code, raw, k))
        if code not in RETRY:
            break
    raise err


def _audio(pcm):
    return {"inline_data": {"mime_type": "audio/wav", "data": base64.b64encode(wav(louder(pcm))).decode("ascii")}}


def voice(pcm, cfg):
    """말하기 (짧은 것, 90 초까지) → 글 한 줄. 0.3 초 미만 · 말소리 없음 = ""."""
    pcm = pcm[:len(pcm) // 2 * 2]
    if len(pcm) < BPS * SHORT_S:
        return ""
    if key()[0] and not speech(pcm):                     # 키가 없으면 아래에서 키 오류를 먼저 알림
        log.info("말하기 %.1f 초 = 말소리 없음 (안 보냄)", len(pcm) / BPS)
        return ""
    t0 = time.monotonic()
    text = " ".join(_ask([{"text": VOICE_PROMPT}, _audio(pcm)], cfg, tries=2).replace(NONE, " ").split())
    log.info("말하기 받아씀 %.1f 초 → %.1f 초 걸림", len(pcm) / BPS, time.monotonic() - t0)
    return text


def live(pcm, cfg, prev=()):
    """회의 녹음 조각 (몇 초) → 한국어 자막 줄들. 0.3 초 미만 · 말소리 없음 = []."""
    pcm = pcm[:len(pcm) // 2 * 2]
    if len(pcm) < BPS * SHORT_S:
        return []
    if key()[0] and not speech(pcm):
        return []
    t0 = time.monotonic()
    prompt = LIVE_PROMPT + (LIVE_PREV + "\n".join(prev) if prev else "")
    txt = _ask([{"text": prompt}, _audio(pcm)], cfg, timeout=LIVE_TIMEOUT_S)
    out = [" ".join(x.split())[:LIVE_X_N] for x in txt.replace(NONE, "").splitlines()]
    out = [x for x in out if x and not x.startswith("```")]
    log.info("자막 %.1f 초 → %d 줄 · %.1f 초 걸림", len(pcm) / BPS, len(out), time.monotonic() - t0)
    return out


def check(cfg):
    """웹앱 「확인」: 지금 키로 모델 하나 읽기 (네트워크). 안 되면 SttError."""
    k, _ = key()
    if not k:
        raise SttError(NO_KEY, 409)
    try:
        code, raw = HTTP("GET", API + model(cfg), {"x-goog-api-key": k}, None, CHECK_S)
    except (OSError, http.client.HTTPException) as e:
        log.warning("제미나이에 못 닿음 %s", type(e).__name__)
        raise SttError("제미나이에 못 닿았어요 · 인터넷을 확인해 주세요")
    if code != 200:
        raise SttError(_why(code, raw, k))
