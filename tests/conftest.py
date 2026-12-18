import pytest

from hermes import stt, update


@pytest.fixture(autouse=True)
def _no_github(monkeypatch):
    """시험은 깃허브에 묻지 않음: 저장소 주소를 비워 update 확인 · 펌웨어 받기가 멈추게 (필요한 시험만 다시 채움)."""
    monkeypatch.setattr(update, "REPO", "")


@pytest.fixture(autouse=True)
def _no_gemini(monkeypatch, tmp_path):
    """시험은 제미나이에 안 닿고 (HTTP 를 막음, 필요한 시험만 가짜로 바꿔 끼움) 이 PC 의 키 · 자료 폴더도 안 씀."""
    def blocked(*a, **k):
        raise AssertionError("시험에서 진짜 네트워크를 부름")
    monkeypatch.setattr(stt, "HTTP", blocked)
    monkeypatch.setattr(stt, "SLEEP", lambda s: None)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("HERMES_DATA", str(tmp_path / "hermes-data-test"))
