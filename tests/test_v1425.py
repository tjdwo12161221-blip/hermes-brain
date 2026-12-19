"""1.4.25: 자주 쓰는 말 · 발표 리모컨 길 · 로그인 쿠키 오래 가기 (화면 쪽 조용 모드 · 상태판은 가상 기기 JS)."""
import json
import time
import types

from hermes import gate, pckey, phrases, webapp
from hermes.agents import claude_history
from hermes.config import Config


def _rec(text, ep="claude-desktop", day="19"):
    return json.dumps({"type": "user", "entrypoint": ep, "timestamp": "2026-12-%sT10:00:00Z" % day,
                       "message": {"role": "user", "content": text}}, ensure_ascii=False)


def test_mine_counts(tmp_path):
    proj = tmp_path / "acct" / "projects" / "C--work"
    proj.mkdir(parents=True)
    lines = [_rec("커밋하고 업데이트해"), _rec("커밋하고  업데이트해"), _rec("자동 실행 말", "sdk-cli"),
             _rec("037942"), _rec("여러\n줄"), _rec("가"), _rec("/checkpoint"), _rec("올려"), _rec("x" * 41)]
    (proj / "a.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (proj / "b.jsonl").write_text(_rec("커밋하고 업데이트해", day="18") + "\n" + _rec("올려") + "\n", encoding="utf-8")   # 올려 = 같은 날 (포크 복사)
    tmp = tmp_path / "acct" / "projects" / "C--Users-x-AppData-Local-Temp-hb-1"
    tmp.mkdir()
    (tmp / "c.jsonl").write_text(_rec("커밋하고 업데이트해") + "\n", encoding="utf-8")
    skip = tmp_path / "acct" / "projects" / claude_history._key("D:/brainwork")
    skip.mkdir()
    (skip / "b.jsonl").write_text(_rec("뇌 작업 폴더 말") + "\n", encoding="utf-8")
    c = phrases.mine_counts([tmp_path / "acct"], ["D:/brainwork"], now=time.time())
    assert c == {"커밋하고 업데이트해": 2, "올려": 1}   # 보낸 날 수 (같은 날 두 번 = 한 번 · 임시 폴더 뺌)


def test_phrases_get_edit(tmp_path):
    cfg = Config(tmp_path / "config.json")
    p = phrases.Phrases(cfg, lambda: [("acct", "work")], clock=lambda: 1000.0,
                        count=lambda dirs, skip: {"올려": 3, "검토해 봐": 2, "한 번": 1})
    p._scan()
    assert p.get()["items"] == [{"t": "올려", "mine": False}, {"t": "검토해 봐", "mine": False}]
    assert p.edit({"add": "  커밋하고   업데이트해 "}) is None
    assert p.get()["items"][0] == {"t": "커밋하고 업데이트해", "mine": True}
    assert p.edit({"del": "올려"}) is None                 # 추천 = 숨김
    assert [x["t"] for x in p.get()["items"]] == ["커밋하고 업데이트해", "검토해 봐"]
    assert p.edit({"add": "올려"}) is None                 # 다시 넣으면 숨김에서 빠짐
    assert cfg.get("phrases")["hide"] == []
    assert p.edit({"del": "커밋하고 업데이트해"}) is None   # 내 말 = 지움
    assert cfg.get("phrases")["mine"] == ["올려"]
    assert p.edit({"add": ""}) and p.edit({"add": "x" * 81}) and p.edit({})
    for i in range(phrases.MINE_MAX):
        p.edit({"add": "말 %d" % i})
    assert p.edit({"add": "하나 더"}) == "내 말은 %d 개까지예요" % phrases.MINE_MAX


def test_phrases_scan_error_keeps_brain(tmp_path):
    def boom(dirs, skip):
        raise RuntimeError("기록 모양")
    p = phrases.Phrases(Config(tmp_path / "c.json"), lambda: [], count=boom)
    p._scan()
    assert p.get() == {"ok": True, "items": [], "busy": False}


def test_gate_routes():
    seen = []
    ph = types.SimpleNamespace(get=lambda: {"ok": True, "items": [], "busy": False},
                               edit=lambda d: None if d.get("add") else "말은 1 ~ 80 자예요")
    def key(k):
        seen.append(k)
        return (None, "슬라이드 쇼") if k == "next" else ("next · prev 만 돼요", "")
    b = types.SimpleNamespace(phrases=ph, pc_key=key)
    assert "/api/phrases" in gate.API_GET and {"/api/phrases", "/api/pc/key"} <= set(gate.API_POST)
    assert gate.api_get(b, "/api/phrases", {}) == (200, {"ok": True, "items": [], "busy": False})
    assert gate.api_post(b, "/api/phrases", {"add": "올려"})[0] == 200
    assert gate.api_post(b, "/api/phrases", {"add": ""}) == (400, {"ok": False, "error": "말은 1 ~ 80 자예요"})
    assert gate.api_post(b, "/api/pc/key", {"key": "next"}) == (200, {"ok": True, "app": "슬라이드 쇼", "error": None})
    assert gate.api_post(b, "/api/pc/key", {"key": "home"})[0] == 409 and seen == ["next", "home"]
    assert gate.api_get(types.SimpleNamespace(), "/api/phrases", {}) == (404, {})


def test_pckey_only_two_keys():
    assert pckey.press("home") == ("next · prev 만 돼요", "")
    assert set(pckey.KEYS) == {"next", "prev"}


def test_cookie_lasts():
    assert webapp.COOKIE_S >= 300 * 86400
