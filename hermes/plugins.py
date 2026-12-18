"""덧붙이기: plugins 폴더들의 .py 를 불러 register(brain) 을 부름 (이름이 _ 로 시작하면 건너뜀).
공개 저장소의 plugins/ 는 비어 있고, 주인 전용 덧붙이기는 자료 폴더의 plugins\\ 에 둡니다.
2 차 이후 brain 이 add_card · screen_slot · on_task 를 내어 줍니다.
"""
import importlib.util
import logging
from pathlib import Path

log = logging.getLogger("hermes.plugins")


def load(folders, brain):
    names = []
    for folder in folders:
        folder = Path(folder)
        if not folder.is_dir():
            continue
        for f in sorted(folder.glob("*.py")):
            if f.name.startswith("_"):
                continue
            try:
                spec = importlib.util.spec_from_file_location("hermes_plugin_" + f.stem, f)
                m = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(m)
                if hasattr(m, "register"):
                    m.register(brain)
                names.append(f.stem)
            except Exception:
                log.exception("덧붙이기 %s 못 불러옴", f.name)
    return names
