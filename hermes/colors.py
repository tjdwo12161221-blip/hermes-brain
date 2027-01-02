"""세션마다 색 (1.6.28). 자료 폴더 colors.json = {"<agent key>:<어댑터 안 id>": "blue"}.

기기에 띄운 세션은 저절로 하나씩 받고 (give) 웹앱에서 바꿈 (webapp.color). 한 번 받은 색은 안 바뀜 (내렸다 다시 띄워도).
색이 없으면 주황. 값 (#E8590C …) 은 화면 쪽에 있고 여기 · 응답은 키만.
뇌 프로세스만 씀 → 켤 때 한 번 읽고 메모리에 둠. MAX 개까지 (오래된 것부터 버림, 지금 띄운 것은 둠).
"""
import json
import logging
import threading
from pathlib import Path

from .config import write_atomic

log = logging.getLogger("hermes.colors")
KEYS = ("orange", "blue", "green", "purple", "pink", "yellow")
MAX = 500


class Colors:
    def __init__(self, path):
        self.path = Path(path)
        self._lk = threading.Lock()
        self._shown = []                               # 마지막으로 띄운 세션들 (정리에서 안 버림)
        self._d = self._load()

    def _load(self):
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return {k: v for k, v in d.items() if v in KEYS} if isinstance(d, dict) else {}

    def get(self, sid):
        with self._lk:
            return self._d.get(sid, KEYS[0])

    def give(self, sids):
        """지금 띄운 세션들 (sids) 가운데 색 없는 것에: 안 쓰는 첫 색, 다 쓰였으면 가장 적게 쓰인 첫 색."""
        with self._lk:
            self._shown = list(sids)
            new = [s for s in self._shown if s not in self._d]
            if not new:
                return
            used = [self._d[s] for s in self._shown if s in self._d]
            for s in new:
                self._d[s] = min(KEYS, key=used.count)
                used.append(self._d[s])
            try:
                self._save()
            except OSError as e:                       # 못 써도 세션 목록은 나와야 함
                log.warning("세션 색을 못 씀: %s", e)

    def set(self, sid, color):
        with self._lk:
            self._d.pop(sid, None)                     # 바꾼 것 = 새것
            self._d[sid] = color
            self._save()

    def _save(self):
        keep = set(self._shown)
        for s in [s for s in self._d if s not in keep][:max(0, len(self._d) - MAX)]:
            del self._d[s]
        write_atomic(self.path, json.dumps(self._d))
