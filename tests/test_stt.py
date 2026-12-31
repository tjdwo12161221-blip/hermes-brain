"""1.3 받아쓰기 (제미나이 API): 네트워크 없이 stt.HTTP 를 가짜로 바꿔 끼움."""
import base64
import io
import json
import logging
import wave

import pytest

from hermes import config, stt
from hermes.config import Config

KEY = "AIzaFAKE-key_0123456789abcdef"
ENV_KEY = "AIzaENV-key_0123456789abcdef"


def ok(text, thought=None):
    parts = ([{"text": thought, "thought": True}] if thought else []) + [{"text": text}]
    return 200, json.dumps({"candidates": [{"content": {"parts": parts}, "finishReason": "STOP"}]}).encode()


class Fake:
    """가짜 제미나이: 답을 차례로 돌려주고 받은 요청을 남김."""

    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def __call__(self, method, url, headers, data, timeout):
        self.calls.append({"method": method, "url": url, "headers": dict(headers),
                           "body": json.loads(data) if data else None})
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a

    def audio(self, i=0):
        """i 번째 요청에 실린 WAV → (표본율, 채널, PCM)."""
        part = self.calls[i]["body"]["contents"][0]["parts"][1]["inline_data"]
        assert part["mime_type"] == "audio/wav"
        with wave.open(io.BytesIO(base64.b64decode(part["data"]))) as w:
            return w.getframerate(), w.getnchannels(), w.readframes(w.getnframes())


@pytest.fixture
def cfg(tmp_path):
    return Config(tmp_path / "c.json")


@pytest.fixture
def keyed(monkeypatch):
    stt.save_key(KEY)
    return monkeypatch


def pcm(seconds, v=1000):
    """말소리 흉내: 0.1 초 조용 · 0.1 초 소리 (크기 v)."""
    n = int(16000 * seconds)
    return b"".join((v if i // 1600 % 2 and i % 2 else -v if i // 1600 % 2 else 0).to_bytes(2, "little", signed=True) for i in range(n))


def wav_file(path, seconds):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(pcm(seconds))
    return path


# ---- 키 · 모델 ----

def test_key_order_file_then_env(monkeypatch):
    assert stt.key() == ("", "") and stt.state(Config(config.data_dir() / "c.json"))["key"] == ""
    monkeypatch.setenv("GEMINI_API_KEY", ENV_KEY)
    assert stt.key() == (ENV_KEY, "env")
    stt.save_key(KEY)
    assert stt.key() == (KEY, "set")
    assert (config.data_dir() / "stt.key").read_text(encoding="utf-8") == KEY
    stt.key_path().write_text("bad key with spaces", encoding="utf-8")   # 깨진 파일 = 환경 변수로
    assert stt.key() == (ENV_KEY, "env")
    stt.save_key("")
    assert not stt.key_path().exists() and stt.key() == (ENV_KEY, "env")
    stt.save_key("")                                                    # 없어도 됨
    monkeypatch.setenv("GEMINI_API_KEY", "x\r\nInjected: 1")            # 머리말에 넣을 수 없는 값 = 없음
    assert stt.key() == ("", "")


def test_save_key_shape():
    for bad in ("short", "a" * 201, "has space key 012345678", "한글키0123456789abcdefgh", "a/b" * 10, None, 5):
        with pytest.raises(ValueError):
            stt.save_key(bad)
    assert not stt.key_path().exists()
    stt.save_key("a" * 20)
    stt.save_key("A-z_9" * 40)
    assert stt.key()[0] == "A-z_9" * 40


def test_model_from_config(cfg):
    assert stt.model(cfg) == "gemini-flash-latest"
    cfg.set("stt_model", "gemini-2.5-pro")
    assert stt.model(cfg) == "gemini-2.5-pro" and stt.state(cfg) == {"key": "", "model": "gemini-2.5-pro"}
    cfg.set("stt_model", "../x?key=1")                                  # 주소에 못 넣는 이름 = 기본
    assert stt.model(cfg) == "gemini-flash-latest"


# ---- 말하기 ----

def test_voice_sends_wav_with_key_header(keyed, cfg, caplog):
    fake = Fake(ok(" 오늘   회의\n시작해 ", thought="생각 조각"))
    keyed.setattr(stt, "HTTP", fake)
    with caplog.at_level(logging.DEBUG):
        assert stt.voice(pcm(1.5) + b"\x01", cfg) == "오늘 회의 시작해"          # 홀수 바이트는 버림 · 한 줄로
    c = fake.calls[0]
    assert c["method"] == "POST"
    assert c["url"] == "https://generativelanguage.googleapis.com/v1beta/models/gemini-flash-latest:generateContent"
    assert c["headers"]["x-goog-api-key"] == KEY and KEY not in c["url"]
    assert fake.audio() == (16000, 1, stt.louder(pcm(1.5)))
    assert "오늘" not in caplog.text and KEY not in caplog.text                # 받아 적은 글 · 키는 로그에 없음


def test_voice_short_or_no_key(cfg, keyed):
    assert stt.voice(pcm(0.2), cfg) == ""                                    # 0.3 초 미만 = 안 보냄 (HTTP 막힘)
    stt.save_key("")
    with pytest.raises(stt.SttError) as e:
        stt.voice(pcm(1), cfg)
    assert str(e.value) == stt.NO_KEY and e.value.code == 409


def test_errors_are_short_and_hide_key(keyed, cfg):
    body = json.dumps({"error": {"code": 400, "message": "API key not valid: " + KEY}}).encode()
    keyed.setattr(stt, "HTTP", Fake((400, body)))
    with pytest.raises(stt.SttError) as e:
        stt.voice(pcm(1), cfg)
    assert "HTTP 400" in str(e.value) and "API key not valid" in str(e.value) and KEY not in str(e.value)
    assert e.value.code == 502
    keyed.setattr(stt, "HTTP", Fake(OSError("down"), OSError("down")))
    with pytest.raises(stt.SttError, match="인터넷이 끊겨"):
        stt.voice(pcm(1), cfg)
    keyed.setattr(stt, "HTTP", Fake((200, json.dumps({"promptFeedback": {"blockReason": "SAFETY"}}).encode())))
    with pytest.raises(stt.SttError, match="거부"):
        stt.voice(pcm(1), cfg)
    keyed.setattr(stt, "HTTP", Fake((200, json.dumps({"candidates": [{"finishReason": "RECITATION"}]}).encode())))
    with pytest.raises(stt.SttError, match="RECITATION"):
        stt.voice(pcm(1), cfg)
    keyed.setattr(stt, "HTTP", Fake((200, b"not json")))
    with pytest.raises(stt.SttError):
        stt.voice(pcm(1), cfg)
    keyed.setattr(stt, "HTTP", Fake((200, json.dumps({"candidates": []}).encode())))
    assert stt.voice(pcm(1), cfg) == ""                                       # 말소리 없음


# ---- 다시 하기 (1.6.0: 끝난 뒤 받아쓰기 · 요약은 뺌, 자막 · 말하기만) ----

def test_ask_retries_only_busy(keyed, cfg):
    fake = Fake((503, b"{}"), (429, b"{}"), ok("됐어요"))
    keyed.setattr(stt, "HTTP", fake)
    assert stt._ask([{"text": "x"}], cfg, tries=3) == "됐어요" and len(fake.calls) == 3
    keyed.setattr(stt, "HTTP", Fake((403, b"{}"), ok("안 감")))                   # 403 은 다시 안 함
    with pytest.raises(stt.SttError, match="403"):
        stt._ask([{"text": "x"}], cfg, tries=3)
    assert not hasattr(stt, "transcribe") and not hasattr(stt, "summarize")


def test_check(keyed, cfg):
    fake = Fake((200, b"{}"))
    keyed.setattr(stt, "HTTP", fake)
    assert stt.check(cfg) is None
    assert fake.calls[0]["method"] == "GET" and fake.calls[0]["url"].endswith("/models/gemini-flash-latest")
    assert fake.calls[0]["headers"] == {"x-goog-api-key": KEY}
    keyed.setattr(stt, "HTTP", Fake((404, json.dumps({"error": {"message": "model not found"}}).encode())))
    with pytest.raises(stt.SttError, match="model not found"):
        stt.check(cfg)
    stt.save_key("")
    with pytest.raises(stt.SttError) as e:
        stt.check(cfg)
    assert e.value.code == 409
