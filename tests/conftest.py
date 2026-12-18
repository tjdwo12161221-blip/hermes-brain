import pytest

from hermes import update


@pytest.fixture(autouse=True)
def _no_github(monkeypatch):
    """시험은 깃허브에 묻지 않음: 저장소 주소를 비워 update 확인 · 펌웨어 받기가 멈추게 (필요한 시험만 다시 채움)."""
    monkeypatch.setattr(update, "REPO", "")
