"""받아쓰기 (1.3): 제미나이 API 로 가상 기기 말하기 (/api/voice) · 회의 녹음 → 글 · 요약.

키 = 자료 폴더 stt.key (웹앱 설정에서 넣음, web.key 처럼 이 윈도우 계정 폴더 안) → 없으면 환경 변수 GEMINI_API_KEY.
키는 머리말 x-goog-api-key 로만 보냄 (주소 · 로그 · 응답 · 오류 글에 안 남김).
모델 = 설정 stt_model (기본 gemini-flash-latest). generativelanguage v1beta models/<모델>:generateContent.
입력 = PCM16 · 16 kHz · 모노 → WAV 로 감싸 inline_data audio/wav. 한 번에 5 분까지, 긴 녹음은 5 분씩 나눠 시각을 이어 붙임.
실시간 자막 (1.4.23) = live(): 회의 녹음 조각 몇 초를 한국어로 (다른 말은 번역), 시간 상한 짧게 · 다시 안 함.
받아 적은 글은 로그에 안 남김 (길이 · 시간만). urllib 만 씀 (새 의존 없음). 시험은 HTTP 를 바꿔 끼움 (네트워크 안 씀).
"""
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
KEY_RE = re.compile(r"^[A-Za-z0-9_\-]{20,200}$")
RATE = 16000                        # 표본율 (PCM16 · 모노 → 1 초 = 32,000 바이트)
BPS = RATE * 2
PART_S = 300                        # 한 번에 보내는 길이 (5 분)
SHORT_S = 0.3                       # 이보다 짧으면 실수로 누른 것 = 빈 글
TIMEOUT_S = 180
CHECK_S = 20
RETRY = (429, 500, 502, 503, 504)
NO_KEY = "받아쓰기 키가 없어요 (PC 웹앱 설정)"
TS = re.compile(r"^\s*\[(\d{1,2}):(\d{2})(?::(\d{2}))?\]\s*(.*)$")

LIVE_TIMEOUT_S = 30
LIVE_X_N = 200                      # 자막 한 줄 글자 수 상한
LIVE_PROMPT = ("회의 녹음의 몇 초짜리 조각이다. 들린 말을 한국어 글로만 적어 그 글만 출력하세요. "
               "한국어로 한 말은 들린 그대로 받아 적고, 다른 언어 (러시아어 · 영어 등) 로 한 말은 자연스러운 한국어로 "
               "번역해서 적으세요 (원문은 쓰지 말 것). 말 한 마디가 끝날 때마다 줄을 바꾸고, 시각 · 화자 · 설명 · 따옴표는 "
               "쓰지 마세요. 앞뒤가 잘린 말은 들린 만큼만. 말소리가 없으면 아무것도 출력하지 마세요.")
LIVE_PREV = "\n바로 앞 자막 (이어지는 말 참고만, 다시 쓰지 말 것):\n"
VOICE_PROMPT = ("짧은 한국어 음성이다. 들린 말을 그대로 받아 적어 그 글만 출력하세요 (설명 · 따옴표 없이). "
                "영어 낱말은 들린 그대로. 말소리가 없으면 아무것도 출력하지 마세요.")
MEET_PROMPT = ("회의 녹음{part}이다. 한국어로 빠짐없이 받아 적어 주세요. 다른 언어로 말한 부분은 들린 그 언어 그대로.\n"
               "형식: 한 줄에 하나씩 [mm:ss] 발언 (이 파일 시작 기준 시각). 화자를 구분할 수 있으면 [mm:ss] 화자: 발언 "
               "(화자 = A · B · C). 말한 그대로, 요약하지 말 것. 잘 안 들리면 (불분명). 숫자는 아라비아 숫자.\n"
               "말소리가 없으면 아무것도 출력하지 마세요.")
SUM_PROMPT = ("다음은 회의 녹음을 받아 쓴 글이다 (시각 {at} · 길이 {dur}). JSON 하나만 출력하세요: "
              '{{"title": "주제 (40 자 안)", "gist": ["요점 (최대 3 개, 각 80 자 안)"], '
              '"todos": ["할 일 (최대 8 개)"], "decisions": ["정해진 것 (최대 8 개)"]}}. '
              "숫자 · 날짜 · 이름은 녹음 그대로. 받아쓰기는 틀린 글자가 있을 수 있으니 문맥으로 고쳐 읽되 없는 내용은 만들지 않음. "
              "할 일 · 정해진 것이 없으면 빈 배열.\n\n받아 쓴 글:\n{body}")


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
    """웹앱 설정: 키 저장 ("" = 지움). 모양 (영숫자 · - _ 20~200 자) 이 틀리면 ValueError."""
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


def fmt_ts(s):
    s = int(s)
    return "%d:%02d:%02d" % (s // 3600, s % 3600 // 60, s % 60) if s >= 3600 else "%02d:%02d" % (s // 60, s % 60)


def shift(text, off):
    """제미나이 글 → 줄들. [mm:ss] 에 조각 시작 초를 더함, 시각 없는 줄은 그대로 (코드 울타리는 뺌)."""
    out = []
    for ln in (text or "").splitlines():
        m = TS.match(ln)
        if m:
            a, b, c = m.group(1), m.group(2), m.group(3)
            s = int(a) * 3600 + int(b) * 60 + int(c) if c else int(a) * 60 + int(b)
            if m.group(4).strip():
                out.append("[%s] %s" % (fmt_ts(s + off), m.group(4).strip()))
        elif ln.strip() and not ln.strip().startswith("```"):
            out.append(ln.strip())
    return out


# ---- 제미나이 ----

def _why(code, raw, k):
    """오류 답 → 짧은 글 (제미나이 오류 글 앞부분, 혹시 키가 들어 있으면 가림)."""
    msg = ""
    try:
        msg = str((json.loads(raw or b"{}").get("error") or {}).get("message") or "")
    except (ValueError, AttributeError):
        pass
    msg = " ".join(msg.replace(k, "***").split())[:120] if k else ""
    return "제미나이 오류 (HTTP %d)%s" % (code, ": " + msg if msg else "")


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


def _ask(parts, cfg, json_out=False, tries=1, timeout=TIMEOUT_S):
    """generateContent 한 번 (429 · 5xx · 끊김은 tries 번까지) → 글."""
    k, _ = key()
    if not k:
        raise SttError(NO_KEY, 409)
    body = {"contents": [{"role": "user", "parts": parts}]}
    if json_out:
        body["generationConfig"] = {"responseMimeType": "application/json"}
    url = API + model(cfg) + ":generateContent"
    data = json.dumps(body).encode("utf-8")
    err = None
    for i in range(tries):
        if i:
            SLEEP(2 * i)
        try:
            code, raw = HTTP("POST", url, {"Content-Type": "application/json", "x-goog-api-key": k}, data, timeout)
        except (OSError, http.client.HTTPException) as e:     # URLError · 시간 초과도 OSError
            err = SttError("제미나이에 못 닿았어요 (%s)" % type(e).__name__)
            continue
        if code == 200:
            return _text(raw)
        err = SttError(_why(code, raw, k))
        if code not in RETRY:
            break
    raise err


def _audio(pcm):
    return {"inline_data": {"mime_type": "audio/wav", "data": base64.b64encode(wav(pcm)).decode("ascii")}}


def voice(pcm, cfg):
    """말하기 (짧은 것, 90 초까지) → 글 한 줄. 0.3 초 미만 = ""."""
    pcm = pcm[:len(pcm) // 2 * 2]
    if len(pcm) < BPS * SHORT_S:
        return ""
    t0 = time.monotonic()
    text = " ".join(_ask([{"text": VOICE_PROMPT}, _audio(pcm)], cfg).split())
    log.info("말하기 받아씀 %.1f 초 → %.1f 초 걸림", len(pcm) / BPS, time.monotonic() - t0)
    return text


def live(pcm, cfg, prev=()):
    """회의 녹음 조각 (몇 초) → 한국어 자막 줄들. 0.3 초 미만 = []."""
    pcm = pcm[:len(pcm) // 2 * 2]
    if len(pcm) < BPS * SHORT_S:
        return []
    t0 = time.monotonic()
    prompt = LIVE_PROMPT + (LIVE_PREV + "\n".join(prev) if prev else "")
    txt = _ask([{"text": prompt}, _audio(pcm)], cfg, timeout=LIVE_TIMEOUT_S)
    out = [" ".join(x.split())[:LIVE_X_N] for x in txt.splitlines()]
    out = [x for x in out if x and not x.startswith("```")]
    log.info("자막 %.1f 초 → %d 줄 · %.1f 초 걸림", len(pcm) / BPS, len(out), time.monotonic() - t0)
    return out


def transcribe(path, cfg):
    """녹음 WAV (16 kHz · 모노 · 16 bit) → (줄들 [mm:ss] 발언, 길이 초). 5 분씩 나눠 보내고 시각을 이어 붙임."""
    lines, off = [], 0
    with wave.open(str(path), "rb") as w:
        if (w.getnchannels(), w.getsampwidth(), w.getframerate()) != (1, 2, RATE):
            raise SttError("녹음 형식이 달라요")
        dur = w.getnframes() / RATE
        n = int(dur // PART_S) + 1
        while True:
            pcm = w.readframes(PART_S * RATE)
            if len(pcm) < BPS * SHORT_S:
                break
            part = " (전체 %d 조각 중 %d 번째, 원래 녹음 %d 분부터)" % (n, off // PART_S + 1, off // 60) if n > 1 else ""
            txt = _ask([{"text": MEET_PROMPT.format(part=part)}, _audio(pcm)], cfg, tries=3)
            lines += shift(txt, off)
            off += PART_S
    return lines, dur


def _strs(v, n, each):
    return [" ".join(str(x).split())[:each] for x in v if isinstance(x, (str, int, float))][:n] if isinstance(v, list) else []


def summarize(lines, cfg, at="", dur=0):
    """받아 쓴 줄 → {title (≤40), gist [≤3], todos [≤8], decisions [≤8]}."""
    body = "\n".join(lines)
    if len(body) > 60000:
        body = body[:30000] + "\n…(중간 생략)…\n" + body[-30000:]
    txt = _ask([{"text": SUM_PROMPT.format(at=at or "모름", dur=fmt_ts(dur), body=body)}], cfg, json_out=True, tries=2)
    try:
        j = json.loads(txt[txt.find("{"): txt.rfind("}") + 1])
    except ValueError:
        raise SttError("요약 답을 못 읽었어요")
    if not isinstance(j, dict):
        raise SttError("요약 답을 못 읽었어요")
    return {"title": " ".join(str(j.get("title") or "").split())[:40], "gist": _strs(j.get("gist"), 3, 80),
            "todos": _strs(j.get("todos"), 8, 120), "decisions": _strs(j.get("decisions"), 8, 120)}


def check(cfg):
    """웹앱 「확인」: 지금 키로 모델 하나 읽기 (네트워크). 안 되면 SttError."""
    k, _ = key()
    if not k:
        raise SttError(NO_KEY, 409)
    try:
        code, raw = HTTP("GET", API + model(cfg), {"x-goog-api-key": k}, None, CHECK_S)
    except (OSError, http.client.HTTPException) as e:
        raise SttError("제미나이에 못 닿았어요 (%s)" % type(e).__name__)
    if code != 200:
        raise SttError(_why(code, raw, k))
