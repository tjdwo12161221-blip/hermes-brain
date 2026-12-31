"""1.6.12 안 될 때: 못 넣은 말이 사라지지 않음 · 받아쓰기 · AI 오류를 쉬운 말로 · 처음 켜기 · 확인 줄."""
import http.server
import json
import os
import threading
import time

import pytest

from hermes import cli, config, local, pair, setup, stt
from hermes.agents import claude_code as cc
from hermes.agents.errs import ko
from hermes.config import Config
from hermes.outbox import RESTARTED, Outbox
from hermes.sessions import Brain
from tests.helpers import wait_until
from tests.test_claude_code import PC, FakeRun, make_p, pc_log, proj, talk
from tests.test_devapps import t  # noqa: F401
from tests.test_sessions import Clock, Fake, cfg
from tests.test_stt import KEY, Fake as Http, keyed, ok, pcm  # noqa: F401
from tests.test_v167 import box, m4a  # noqa: F401


# ---- 보낼 말 ----

def test_queued_words_survive_restart_as_failed(tmp_path):
    """뇌가 꺼지면 대기 말은 못 들어감 → 다시 켜면 「못 넣은 말」 로 보임 (전엔 말없이 사라짐)."""
    clk, f = Clock(), tmp_path / "outbox.json"
    a = Outbox(clk, f)
    m1 = a.new("claude:1", "첫 말")
    a.mark("claude:1", m1, "queued")
    m2 = a.new("claude:1", "둘째 말 " + "길게 " * 20)
    a.mark("claude:1", m2, "queued")
    a.mark("claude:1", m1, "got")                                  # 들어간 것은 안 남김
    b = Outbox(clk, f)
    r = b.rows("claude:1")
    assert [(x["st"], x["why"]) for x in r] == [("fail", RESTARTED)] and r[0]["text"].startswith("둘째 말")
    assert Outbox(clk, f).rows("claude:1")                         # 보기 전에 또 꺼져도 남음
    assert b.mark("claude:1", r[0]["mid"], "drop") and not b.rows("claude:1")
    assert not Outbox(clk, f).rows("claude:1")


def test_failed_row_leaves_after_a_day_and_bad_file_is_ignored(tmp_path):
    clk, f = Clock(), tmp_path / "outbox.json"
    a = Outbox(clk, f)
    a.mark("s", a.new("s", "말"), "fail", why="까닭")
    clk.t += 3600 * 23
    assert a.rows("s")[0]["why"] == "까닭"
    clk.t += 3600 * 2
    assert a.rows("s") == []
    f.write_text("{깨짐", encoding="utf-8")
    assert Outbox(clk, f).rows("s") == []


def test_pump_error_is_shown_and_can_be_cleared(tmp_path, monkeypatch):
    """PC 앱 차례 끝을 기다리던 말이 끝내 못 들어감 = 세션 줄 outbox 에 fail + 까닭 (전엔 로그만)."""
    monkeypatch.setattr(cc, "PUMP_S", 0.03)
    a = make_p(tmp_path, FakeRun([]))
    a.key = "claude"
    b = Brain([a], cfg(tmp_path, claude=True), spawn=lambda f: f())
    pc_log(tmp_path, talk(proj(tmp_path), done=False), age=1)
    a.pick(PC, True)
    monkeypatch.setattr(a, "_deliver", lambda sid, d, items: (False, None))
    r = b.send("claude:" + PC, "이것 좀")[1]
    assert r["how"] == "queued"
    monkeypatch.setattr(a, "_deliver", lambda sid, d, items: (True, "그 세션 폴더가 없어요"))
    wait_until(lambda: b.outbox.rows("claude:" + PC)[0]["st"] == "fail")
    assert b.outbox.rows("claude:" + PC)[0]["why"] == "그 세션 폴더가 없어요"
    assert b.outbox_cancel("claude:" + PC, r["mid"]) == (200, {"ok": True, "error": None})
    assert b.outbox.rows("claude:" + PC) == []


def test_new_session_can_retry_right_after_failure(tmp_path):
    clk = Clock()
    a = Fake("aa", st=("logged_out", "x"))
    br = Brain([a], cfg(tmp_path, aa=True), clock=clk, spawn=lambda f: f())
    br.status("aa")
    assert br.new("일") == br.new("일") != "새 세션은 10 초에 하나만 열어요"
    a._st = a.st = ("ready", "")


# ---- 쉬운 말 ----

@pytest.mark.parametrize("raw, has", [
    ("Claude AI usage limit reached|1797811800", "사용 한도"),
    ("You've hit your limit · resets 3pm (Asia/Seoul)", "사용 한도"),
    ("Invalid API key · Please run /login", "/login"),
    ('API Error: 401 {"type":"error","error":{"type":"authentication_error","message":"OAuth token has expired"}}', "/login"),
    ('API Error: 529 {"type":"error","error":{"type":"overloaded_error","message":"Overloaded"}}', "바빠"),
    ("API Error: Connection error.", "인터넷"),
    ("Prompt is too long", "너무 길어"),
])
def test_ai_errors_in_plain_korean(raw, has):
    got = ko(raw)
    assert has in got and "{" not in got and not got.startswith("API")


def test_unknown_error_stays():
    assert ko("모르는 오류 xyz") == "모르는 오류 xyz" and ko("") == "" and ko(None) is None
    assert "3pm" in ko("You've hit your limit · resets 3pm (Asia/Seoul)")      # 언제 풀리는지는 남김


@pytest.mark.parametrize("code, msg, has", [
    (429, "Your prepayment credits are depleted.", "크레딧"),
    (429, "You exceeded your current quota", "한도"),
    (400, "API key not valid. Please pass a valid API key.", "키가 안 맞아요"),
    (403, "Permission denied", "키가 안 맞아요"),
    (503, "The model is overloaded.", "바빠요"),
    (404, "model not found", "모델"),
])
def test_stt_errors_in_plain_korean(keyed, tmp_path, code, msg, has):  # noqa: F811
    keyed.setattr(stt, "HTTP", Http(*[(code, json.dumps({"error": {"message": msg + " " + KEY}}).encode())] * 2))
    with pytest.raises(stt.SttError) as e:
        stt.voice(pcm(1), Config({}))
    assert has in str(e.value) and "HTTP %d" % code in str(e.value) and KEY not in str(e.value)


def test_voice_tries_once_more_when_cut(keyed):  # noqa: F811
    fake = Http(OSError("down"), ok("됐어요"))
    keyed.setattr(stt, "HTTP", fake)
    assert stt.voice(pcm(1), Config({})) == "됐어요" and len(fake.calls) == 2
    keyed.setattr(stt, "HTTP", Http(OSError("a"), OSError("b")))
    with pytest.raises(stt.SttError) as e:
        stt.voice(pcm(1), Config({}))
    assert "OSError" not in str(e.value) and "인터넷" in str(e.value)


def test_new_style_gemini_key_is_taken(monkeypatch):
    monkeypatch.setattr(stt, "key", lambda: ("", None))
    stt.save_key("AQ.Ab8RN6" + "x" * 40)


# ---- 처음 켜기 ----

class Other(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"<html>other</html>")

    def log_message(self, *a):
        pass


@pytest.fixture
def web(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_DATA", str(tmp_path))
    c = config.Config()
    opened = []
    monkeypatch.setattr(cli.webbrowser, "open", opened.append)
    monkeypatch.setattr(cli, "OPEN_WAIT_S", 2)
    srvs = []

    def up(handler):
        s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        srvs.append(s)
        c.set("web_port", s.server_address[1])
        return s
    yield type("W", (), {"c": c, "opened": opened, "up": staticmethod(up), "dir": tmp_path})
    for s in srvs:
        s.shutdown()
        s.server_close()


def brain_handler():
    return type("H", (Other,), {"server_version": local.Handler.server_version, "sys_version": ""})


def test_open_starts_brain_when_off(web, monkeypatch, capsys):
    """setup 바로 뒤 open: 전엔 「뇌가 꺼져 있어요」 로 끝남 → 켜고 나서 엶."""
    s = web.up(brain_handler())
    port = s.server_address[1]
    s.shutdown(), s.server_close()

    def start():
        (web.dir / "web.key").write_text("k" * 40, encoding="utf-8")
        n = http.server.ThreadingHTTPServer(("127.0.0.1", port), brain_handler())
        threading.Thread(target=n.serve_forever, daemon=True).start()
        return True
    monkeypatch.setattr(cli.update, "start_brain", start)
    assert cli.main(["open"]) == 0 and web.opened == ["http://127.0.0.1:%d/open?k=%s" % (port, "k" * 40)]


def test_open_says_when_other_program_has_the_port(web, capsys):
    s = web.up(Other)
    (web.dir / "web.key").write_text("k" * 40, encoding="utf-8")
    assert cli.main(["open"]) == 1 and web.opened == []            # 열쇠 든 주소를 남의 프로그램에 안 보냄
    out = capsys.readouterr().out
    assert str(s.server_address[1]) in out and "다른 프로그램" in out


def test_open_tells_why_brain_did_not_start(web, monkeypatch, capsys):
    s = web.up(Other)
    s.shutdown(), s.server_close()
    monkeypatch.setattr(cli.update, "start_brain", lambda: (web.dir / "start_error.txt").write_text(
        "포트 47620 을 다른 프로그램이 쓰고 있어요", encoding="utf-8") > 0)
    assert cli.main(["open"]) == 1
    assert "포트 47620 을 다른 프로그램이 쓰고 있어요" in capsys.readouterr().out


def test_run_leaves_reason_when_port_is_taken(web, monkeypatch, capsys):
    """로그온 자동 켜기는 창이 없음 → 왜 못 켰는지 파일로 (전엔 사흘 동안 말없이 꺼져 있었음)."""
    def boom(c):
        raise OSError(10048, "in use")
    monkeypatch.setattr(cli, "start", boom)
    monkeypatch.setattr(cli.winjob, "kill_children_on_exit", lambda: None)
    assert cli.main(["run"]) == 1
    why = (web.dir / "start_error.txt").read_text(encoding="utf-8")
    assert "포트" in why and why in capsys.readouterr().out


# ---- 확인 줄 ----

def test_doctor_version_first_and_no_device_is_fine(tmp_path):
    from hermes import __version__
    lines = setup.doctor(Config(tmp_path / "c.json"), [], gdir=tmp_path / "g", data=tmp_path, port_check=lambda h, p: True)
    assert lines[0] == (True, "판 %s" % __version__)
    assert next(ok for ok, x in lines if "짝 맞춘 기기" in x) is True          # 기기는 없어도 됨 (README 5 분 시작)


def test_doctor_says_logged_out(tmp_path):
    c = Config(tmp_path / "c.json")
    c.set_agent("claude", on=True)
    a = make_p(tmp_path, FakeRun([(1, json.dumps({"loggedIn": False}), "")]))
    a.key = "claude"
    line = next(x for x in setup.doctor(c, [a], gdir=tmp_path / "g", data=tmp_path, port_check=lambda h, p: True)
                if x[1].startswith("claude"))
    assert line[0] is False and "/login" in line[1]
    a = make_p(tmp_path, FakeRun([(1, "모르는 출력", "")]))            # 확실할 때만 말함
    a.key = "claude"
    assert (True, "claude: 준비됨") in setup.doctor(c, [a], gdir=tmp_path / "g", data=tmp_path, port_check=lambda h, p: True)


def test_commands_in_messages_are_full_paths():
    assert config.cmd("setup") == r"~\hermes-brain\bin\hermes.exe setup"


def test_same_name_device_waiting_is_replaced(tmp_path):
    """QR 만 띄우고 못 붙인 기기 = 같은 이름으로 바로 다시 (전엔 10 분 동안 「같은 이름의 기기가 있어요」)."""
    g = tmp_path / "g"
    a = pair.add(g, "내 기기", wait_s=600)
    b = pair.add(g, "내 기기", wait_s=600)
    assert a != b and len(pair.load(g)) == 1
    pair.confirm(g, "내 기기")
    with pytest.raises(ValueError, match="같은 이름"):
        pair.add(g, "내 기기", wait_s=600)


def test_pick_says_which_reason(tmp_path):
    a = make_p(tmp_path, FakeRun([]))
    assert a.pick(PC, True) is False and "기록" in a.pick_why(PC)
    pc_log(tmp_path, talk(proj(tmp_path)))
    assert a.pick(PC, True) is True
    a.picked_file.write_text(json.dumps(["%08d-0000-4000-8000-000000000000" % i for i in range(cc.PICK_MAX)]), encoding="utf-8")
    assert a.pick(PC, True) is False and str(cc.PICK_MAX) in a.pick_why(PC)


def test_too_big_recording_is_told(box):  # noqa: F811
    box.on()
    box.w.size_max = 100
    (box.d / "긴 회의.m4a").write_bytes(m4a(9))
    box.w.scan(), box.w.scan()
    assert box.all() == [] and "긴 회의.m4a" in box.w.state()["err"]
    box.w.scan()
    assert "긴 회의.m4a" in box.w.state()["err"]                    # 다음 훑기에 안 지워짐
