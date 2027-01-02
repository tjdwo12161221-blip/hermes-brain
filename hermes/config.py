"""설정 파일 하나 + 자료 폴더.

자료 폴더 = %USERPROFILE%\\hermes-brain (관제탑 hermes-data 와 따로. 시험은 환경 변수 HERMES_DATA 로 바꿈).
설정은 두 단계까지 기본값과 합칩니다 (예: agents.gemini.consent 만 있어도 나머지는 기본값).
뇌가 도는 중 다른 프로세스 (hermes echo on · 손 편집) 가 파일을 고쳐도 읽을 때 · 쓸 때 다시 읽어 반영합니다.
"""
import json
import os
import re
import threading
import time
from pathlib import Path

SURROGATE = re.compile("[\ud800-\udfff]")

DEFAULTS = {
    "gate_host": "lan",             # "lan" = 이 PC 사내망 주소 (켤 때 찾음)
    "gate_port": 47620,
    "web_port": 47621,
    "new_agent": "claude",          # 기기에서 「새 세션」 = 이 AI
    "auto_sessions": True,          # 하루 안에 쓴 PC 클로드 세션을 고르지 않아도 기기에 (1.6.2)
    "turn_timeout_s": 1800,         # 차례 하나 최대 30 분
    "claude_mode": None,            # None = PC 클로드 허락 설정 따름. 시험 때만 "default"
    "agents": {
        "claude": {"on": True},     # 기본 계정 (기본 폴더). 더한 클로드 계정 = claude2 · claude3 … {on, name, dir}
        "gemini": {"on": True, "consent": False},
        "echo": {"on": False},      # 시험용
    },
    "phone_host": "",               # 폰용 주소 (테일스케일 이름:포트, hermes phone 이 적음 · 1.6.9)
    "rec_watch": {"on": False, "dir": ""},   # 폰 녹음이 들어오는 PC 폴더 (1.6.7, recwatch.py)
    "view_servers": [],             # 답 속 파일 보기에서 열어도 되는 서버 공유의 서버 이름 (비면 서버 공유는 안 엶, viewer.py)
    "device": {},                   # 기기 설정 (/api/settings) 그대로
}


CLI = r"~\hermes-brain\bin\hermes.exe"     # 안내에 적는 명령 (Path 등록은 설치할 때 고른 사람만 → 늘 전체 경로, PowerShell 에 그대로 붙여 넣음 · 1.6.12)


def cmd(what) -> str:
    return "%s %s" % (CLI, what)


def data_dir() -> Path:
    d = Path(os.environ.get("HERMES_DATA") or (Path.home() / "hermes-brain"))
    d.mkdir(parents=True, exist_ok=True)
    return d


def gate_dir() -> Path:
    return data_dir() / "gate"


def work_dir() -> Path:
    return data_dir() / "work"


def agent_store(key: str) -> Path:
    return data_dir() / "agents" / key / "sessions.json"


def clean_text(v):
    """짝 없는 대리 문자 (\\ud83d 등, UTF-8 로 못 씀) → U+FFFD. dict · list 는 안까지 (키 포함)."""
    if isinstance(v, str):
        return SURROGATE.sub("\ufffd", v)
    if isinstance(v, dict):
        return {clean_text(k): clean_text(x) for k, x in v.items()}
    if isinstance(v, list):
        return [clean_text(x) for x in v]
    return v


def write_atomic(path: Path, text: str) -> None:
    """반쯤 쓴 파일이 안 남게 임시 파일 → 바꿔치기.
    윈도우는 누가 그 파일을 열고 있으면 바꿔치기가 막혀서 (PermissionError) 1 초까지 다시 해 봄.
    UTF-8 로 못 쓰는 글자는 ? 로 (저장 실패로 멈추지 않게)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8", errors="replace", newline="\n")
    for i in range(20):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if i == 19:
                raise
            time.sleep(0.05)


def _copy(v):
    return json.loads(json.dumps(v))


class Config:
    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path else data_dir() / "config.json"
        self._lk = threading.Lock()
        self._sig = self._stat()
        self.data = self._load() or _copy(DEFAULTS)

    def _stat(self):
        """파일이 바뀌었나 볼 표 (바꿔치기 = 새 파일 번호, 손 편집 = 시각 · 크기)."""
        try:
            st = self.path.stat()
            return st.st_mtime_ns, st.st_size, st.st_ino
        except OSError:
            return None

    def _load(self) -> dict | None:
        """파일 + 기본값. 파일이 없으면 기본값, 못 읽거나 깨졌으면 None (쓰는 중일 수 있음)."""
        d = _copy(DEFAULTS)
        try:
            got = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            got = {}
        except (OSError, ValueError):
            return None
        if not isinstance(got, dict):
            return None
        for k, v in got.items():
            if isinstance(v, dict) and isinstance(d.get(k), dict):
                for k2, v2 in v.items():
                    if isinstance(v2, dict) and isinstance(d[k].get(k2), dict):
                        d[k][k2].update(v2)
                    else:
                        d[k][k2] = v2
            else:
                d[k] = v
        return d

    def _fresh(self, force=False) -> None:                  # _lk 안에서만 부름
        """파일이 바뀌었으면 (또는 force) 다시 읽음. 깨진 파일이면 지금 값을 그대로 둠."""
        sig = self._stat()
        if not force and sig == self._sig:
            return
        d = self._load()
        if d is not None:
            self.data, self._sig = d, sig

    def _save(self) -> None:
        write_atomic(self.path, json.dumps(self.data, ensure_ascii=False, indent=1))
        self._sig = self._stat()

    def get(self, key, default=None):
        with self._lk:
            self._fresh()
            return _copy(self.data.get(key, default))

    def agent(self, key: str) -> dict:
        with self._lk:
            self._fresh()
            return _copy(self.data["agents"].get(key) or {})

    def set(self, key, value) -> None:
        with self._lk:
            self._fresh(force=True)                         # 다른 프로세스가 고친 값을 덮어쓰지 않게
            self.data[key] = _copy(value)
            self._save()

    def set_agent(self, key: str, **kw) -> None:
        with self._lk:
            self._fresh(force=True)
            self.data["agents"].setdefault(key, {}).update(kw)
            self._save()

    def del_agent(self, key: str) -> None:
        """더한 계정 빼기 (없으면 그대로)."""
        with self._lk:
            self._fresh(force=True)
            if self.data["agents"].pop(key, None) is not None:
                self._save()
