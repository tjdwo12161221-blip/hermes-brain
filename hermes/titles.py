"""세션 이름 바꾸기 (기기에 보일 이름). 자료 폴더 titles.json = {"<agent key>:<어댑터 안 id>": "이름"}.

"" = 원래 이름 (지움). 웹앱이 바꾸고 (webapp.rename), 뇌가 기기 목록 제목에 씀 (sessions.Brain.state).
뇌 프로세스만 씀 → 켤 때 한 번 읽고 메모리에 둠. 쓰기는 임시 파일 → 바꿔치기. 끝없이 쌓이지 않게 MAX 개까지 (오래된 것부터 버림).
"""
import json
import threading
from pathlib import Path

from .agents.runner import one_line
from .config import clean_text, write_atomic

TITLE_N = 40
MAX = 500


class Titles:
    def __init__(self, path):
        self.path = Path(path)
        self._lk = threading.Lock()
        self._d = self._load()

    def _load(self):
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        if not isinstance(d, dict):
            return {}
        return {k: v for k, v in d.items() if isinstance(k, str) and isinstance(v, str) and v}

    def get(self, sid):
        with self._lk:
            return self._d.get(sid, "")

    def all(self):
        with self._lk:
            return dict(self._d)

    def set(self, sid, title):
        """이름 바꾸기 ("" = 원래 이름으로). 공백은 한 칸으로, TITLE_N 자까지."""
        title = one_line(clean_text(str(title or "")), TITLE_N)
        with self._lk:
            self._d.pop(sid, None)                     # 바꾼 것 = 새것 (오래된 것부터 버리게 끝으로)
            if title:
                self._d[sid] = title
            while len(self._d) > MAX:
                self._d.pop(next(iter(self._d)))
            write_atomic(self.path, json.dumps(self._d, ensure_ascii=False))
