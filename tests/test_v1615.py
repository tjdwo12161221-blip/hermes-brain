"""1.6.15: 멈춤도 폰 알림 · 폰 앱이 받으면 크롬은 쉼 · 열쇠를 바꾸면 폰 알림도 끊김 · 고른 답 표시 · 이름 Collo · 「뇌」 → 「PC」."""
import json
import os
import re
import sys
from pathlib import Path

import pytest

from hermes import mail, webapp, winsetup
from hermes import webpush as wp
from tests.test_webapp import app  # noqa: F401  (시험 틀)
from tests.test_webpush import APPLE, _push, _sub

ROOT = Path(__file__).resolve().parent.parent
FCM = "https://fcm.googleapis.com/fcm/send/abc"
WORK = {"id": "claude:a", "title": "주문", "state": "working"}
ASK = {"id": "claude:a", "title": "주문", "state": "question",
       "req": {"id": "claude:a:q-1", "kind": "ask", "questions": [{"q": "어느 쪽으로 할까요?"}]}}


# ---- 멈춤 ----
def test_stopped_session_rings_with_reason(tmp_path):
    p, sent, t = _push(tmp_path)
    p.add(_sub())
    p.brain.rows = [WORK]
    p.tick()
    stop = {"id": "claude:a", "title": "주문", "state": "stalled", "note": "한도를 다 썼어요 · 3 시에 풀림", "text": "지난 답"}
    p.brain.rows = [stop]
    assert p.tick() == 1 and len(sent) == 1
    assert p.line(stop)["b"] == "멈춤 · 한도를 다 썼어요 · 3 시에 풀림"     # 까닭이 먼저 (지난 답 아님)
    assert p.tick() == 0                                                  # 그대로면 한 번만


def test_stopped_rings_when_only_important_and_for_auto_sessions(tmp_path):
    p, sent, t = _push(tmp_path)
    p.add(_sub())
    p.brain.rows = [dict(WORK, auto=True)]
    p.tick()
    p.brain.set = {"alerts": "important"}                                 # 질문 · 멈춤만
    p.brain.rows = [dict(WORK, auto=True, state="stalled", note="오류")]
    assert p.tick() == 1 and len(sent) == 1


def test_login_lost_row_rings_once_when_it_appears(tmp_path):
    p, sent, t = _push(tmp_path)
    p.add(_sub())
    p.notes()
    row = {"id": "claude:_", "title": "클로드", "state": "stalled", "note": "로그인이 풀렸어요"}
    p.brain.rows = [row, WORK]
    assert p.tick() == 0                                                  # 켤 때 이미 풀려 있으면 조용히
    p.brain.rows = [WORK]
    p.tick()
    p.brain.rows = [row, WORK]                                            # 쓰는 중에 풀림 = 없던 줄이 생김
    assert p.tick() == 1 and p.tick() == 0
    it = p.notes(p.run, 0)["items"][-1]
    assert it["b"] == "멈춤 · 로그인이 풀렸어요" and it["u"] == "/device"      # 세션이 아님 = 그냥 기기 화면


# ---- 두 번 울림 ----
def test_chrome_rests_while_phone_app_takes_it(tmp_path):
    p, sent, t = _push(tmp_path)
    p.add(_sub(FCM))
    p.add(_sub())                                                         # 아이폰은 그대로
    p.notes()
    p.brain.rows = [WORK]
    p.tick()
    p.brain.rows = [ASK]
    assert p.tick() == 1 and [u for u, _ in sent] == [APPLE]
    d = p.notes(p.run, 0)
    p.notes(p.run, d["next"])                                             # 앱이 받고 다음을 물음
    t.now += wp.LATE_GAP_S + 1
    p.tick()
    assert [u for u, _ in sent] == [APPLE]


def test_chrome_rings_if_app_did_not_take_it(tmp_path):
    p, sent, t = _push(tmp_path)
    p.add(_sub(FCM))
    p.notes()
    p.brain.rows = [WORK]
    p.tick()
    p.brain.rows = [ASK]
    assert p.tick() == 1 and not sent
    t.now += wp.LATE_GAP_S + 1                                            # 앱이 안 가져감 (꺼짐 · 막힘) → 크롬이 울림
    p.tick()
    assert [u for u, _ in sent] == [FCM]


def test_pc_chrome_and_silent_app_ring_as_before(tmp_path):
    p, sent, t = _push(tmp_path)
    p.add(_sub(FCM), phone=False)                                         # PC 크롬 = 폰 앱과 상관없음
    p.notes()
    p.brain.rows = [WORK]
    p.tick()
    p.brain.rows = [ASK]
    assert p.tick() == 1 and len(sent) == 1
    p.add(_sub(FCM), phone=True)
    t.now += 3600                                                         # 앱이 한 시간째 안 옴 → 안 기다리고 바로
    p.brain.rows = [dict(WORK, state="done", note="됨")]
    assert p.tick() == 1 and len(sent) == 2


# ---- 열쇠 바꾸기 ----
def test_clear_drops_everything(tmp_path):
    p, sent, t = _push(tmp_path, {APPLE: 503})
    p.add(_sub())
    p.brain.rows = [WORK]
    p.tick()
    p.brain.rows = [ASK]
    p.tick()
    assert p._late
    p.clear()
    assert p.subs() == [] and not p._late and not p._notes
    p._late[(APPLE, "claude:a")] = [dict(wp.clean_sub(_sub())), {"t": "a", "b": "b", "sid": "claude:a"}, None, t.now, t.now, 0]
    n = len(sent)
    p.late({})                                                            # 끊은 뒤 늦게 쌓인 것도 안 보냄
    assert len(sent) == n and not p._late


def test_new_key_cuts_phone_alerts(app, tmp_path):
    p, sent, t = _push(tmp_path)
    app.web.push = p
    p.add(_sub())
    assert app.call("POST", "/api/web/key_new", {})[0] == 200
    assert p.subs() == []
    assert app.call("POST", "/api/push/login", {}, cookie=None)[0] == 409   # 옛 폰은 알림으로 못 들어옴


# ---- 고른 답 ----
def test_outlook_button_gone_but_others_stay():
    assert set(mail.PRESETS) == {"daum", "naver", "gmail"}                # 앱 비밀번호 방식을 마이크로소프트가 막음
    fx = json.loads((ROOT / "tests" / "fixtures" / "web_fake.json").read_text(encoding="utf-8"))
    assert "outlook" not in json.dumps(fx)


# ---- 이름 · 말 ----
def test_visible_name_is_collo():
    w = ROOT / "hermes" / "web"
    m = json.loads((w / "manifest.webmanifest").read_text(encoding="utf-8"))
    assert m["name"] == m["short_name"] == "Collo" and m["start_url"] == "/device"
    for f in ("index.html", "device.html"):
        assert re.search(r"<title>Collo", (w / f).read_text(encoding="utf-8")), f
    assert wp.TEST["t"] == "Collo"
    assert '"Hermes"' not in (w / "sw.js").read_text(encoding="utf-8")


def test_screen_never_says_brain():
    w = ROOT / "hermes" / "web"
    for f in ("device.js", "device-ui.js", "app.js"):
        src = re.sub(r"/\*.*?\*/", "", (w / f).read_text(encoding="utf-8"), flags=re.S)
        code = "\n".join(re.sub(r"(^|\s)//.*$", "", ln) for ln in src.split("\n"))
        assert "뇌" not in code, (f, code[max(0, code.find("뇌") - 40):code.find("뇌") + 40])
    for s in (webapp.LOCKED,):
        assert "뇌" not in s


# ---- 14 `hermes` 만 쳐도 되게: 설치할 때 묻기 (INSTALL.md 의 블록을 임시 레지스트리 키에서 돌려 봄) ----

def _blocks(word):
    text = (ROOT / "INSTALL.md").read_text(encoding="utf-8")
    return [b for b in re.findall(r"```powershell\n(.*?)```", text, re.S) if word in b]


@pytest.mark.skipif(sys.platform != "win32", reason="윈도우 레지스트리")
def test_install_asks_then_adds_and_removes_path(tmp_path):
    import winreg
    text = (ROOT / "INSTALL.md").read_text(encoding="utf-8")
    assert re.search(r"## \d[^\n]*`hermes` 만 쳐도", text) and "먼저 물" in text
    add, rem = _blocks("$old.TrimEnd")[0], _blocks("-ne $bin")[0]
    key = "Software\\HermesBrainTest%d" % os.getpid()
    want = str(Path(os.environ["USERPROFILE"]) / "hermes-brain" / "bin")

    def run(b):
        b = b.replace("OpenSubKey('Environment'", "OpenSubKey('%s'" % key)
        b = "\n".join(x for x in b.splitlines() if "HERMES_BRAIN_TMP" not in x)     # 진짜 환경 변수는 안 건드림
        assert "'Environment'" not in b and "SetEnvironmentVariable" not in b
        code, out = winsetup.call(winsetup.ps_args(b), timeout=60)
        assert code == 0, out

    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key) as k:
            first = r"%USERPROFILE%\tools;C:\Some Dir\bin;"
            winreg.SetValueEx(k, "Path", 0, winreg.REG_EXPAND_SZ, first)
            run(add)
            assert winreg.QueryValueEx(k, "Path") == (first + want, winreg.REG_EXPAND_SZ)     # %…% 그대로 · 맨 뒤에
            run(add)
            assert winreg.QueryValueEx(k, "Path")[0].count(want) == 1                         # 두 번 돌려도 하나
            run(rem)
            assert winreg.QueryValueEx(k, "Path") == (first.rstrip(";"), winreg.REG_EXPAND_SZ)
            winreg.DeleteValue(k, "Path")                                                     # Path 가 아예 없는 PC
            run(add)
            assert winreg.QueryValueEx(k, "Path")[0] == want
    finally:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key)
