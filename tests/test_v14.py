"""1.4: 객관식 (AskUserQuestion) · 「▸ 다음」 후보 · 답 속 파일 보기."""
import threading
import time

import pytest

from pathlib import Path

from hermes import permit, permit_mcp, viewer
from hermes.agents.runner import next_opts
from tests.helpers import wait_until

QS = {"questions": [{"question": "어느 안?", "header": "안", "multiSelect": False,
                     "options": [{"label": "1안", "description": "가"}, {"label": "2안"}]},
                    {"question": "색?", "header": "색", "multiSelect": True,
                     "options": [{"label": "빨강"}, {"label": "파랑"}]}]}


def test_next_opts():
    assert next_opts("답\n\n▸ 다음: 열었어 | 문구 고쳐 | 끝\n") == ["열었어", "문구 고쳐", "끝"]
    assert next_opts("**▸ 다음:** 올려 둬 | 끝") == ["올려 둬", "끝"]
    assert next_opts("▸ 다음: 가 | 나\n뒤에 글") == []          # 맨 끝 줄만
    assert next_opts("없음") == [] and next_opts(None) == []


def _ask(P, sid="claude:aaa"):
    show, _ = permit.slim("AskUserQuestion", QS)
    out = {}
    t = threading.Thread(target=lambda: out.update(r=P.ask(sid, "AskUserQuestion", show)), daemon=True)
    t.start()
    wait_until(lambda: P.pending(sid))
    return t, out, P.pending(sid)


def test_ask_question_even_when_allow_all():
    P = permit.Permits(auto=lambda: True)
    t, out, req = _ask(P)
    assert req["kind"] == "ask" and [q["q"] for q in req["questions"]] == ["어느 안?", "색?"]
    assert req["questions"][1]["multi"] and req["questions"][0]["options"][0] == {"label": "1안", "desc": "가"}
    assert P.answer("claude:aaa", None, qid=req["id"], answers={"어느 안?": "9안", "색?": "빨강"}) == permit.BAD_ANS
    assert P.answer("claude:aaa", None, qid=req["id"], answers={"어느 안?": "1안"}) == permit.BAD_ANS
    assert P.answer("claude:aaa", None, qid=req["id"], answers={"어느 안?": "2안", "색?": "빨강, 파랑"}) is None
    t.join(2)
    assert out["r"]["behavior"] == "allow"
    assert out["r"]["updatedInput"]["answers"] == {"어느 안?": "2안", "색?": "빨강, 파랑"}


def test_ask_deny():
    P = permit.Permits()
    t, out, req = _ask(P)
    assert P.answer("claude:aaa", "deny", qid=req["id"]) is None
    t.join(2)
    assert out["r"]["behavior"] == "deny"


def test_mcp_returns_original_question_text():
    long_q = "아주 " * 300 + "긴 질문?"
    inp = {"questions": [{"question": long_q, "header": "h", "options": [{"label": "네"}, {"label": "아니"}]}]}
    shown = permit.ask_qs(inp["questions"])[0]["q"]
    assert shown != long_q
    assert permit.orig_answers(inp, {shown: "네"}) == {long_q: "네"}
    assert permit_mcp.ASK_TOOL == "AskUserQuestion"


@pytest.fixture
def pdf(tmp_path):
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument.new()
    doc.new_page(200, 300)
    doc.new_page(300, 200)
    p = tmp_path / "보고서.pdf"
    doc.save(str(p))
    doc.close()
    return p


class _B:
    def __init__(self, txt):
        self.txt = txt

    def session(self, sid, n):
        return {"id": sid, "feed": [{"me": "", "items": [{"t": self.txt}]}]} if sid == "claude:aaa" else None


def test_view_pdf(pdf, tmp_path):
    v = viewer.Viewer(_B("만든 파일: `%s`" % pdf), tmp_path / "view")
    assert v.open("claude:aaa", str(tmp_path / "x.docx"))[0] == 415
    assert v.open("claude:bbb", str(pdf))[0] == 404                 # 그 세션 답에 없음
    assert v.open("claude:aaa", str(tmp_path / "없는.pdf"))[0] == 404
    code, d = v.open("claude:aaa", str(pdf))
    assert code == 200 and d["kind"] == "pdf" and d["name"] == "보고서.pdf"
    assert d["pages"] == [{"w": 200.0, "h": 300.0}, {"w": 300.0, "h": 200.0}]
    code, b = v.page(d["id"], 2, 360)
    assert code == 200 and b[:2] == b"\xff\xd8"
    from PIL import Image
    import io
    assert Image.open(io.BytesIO(b)).size == (360, 240)
    assert v.page(d["id"], 3, 360)[0] == 400 and v.page(d["id"], 1, 500)[0] == 400
    assert v.page("0" * 16, 1, 360)[0] == 404
    v2 = viewer.Viewer(_B(""), tmp_path / "view")                   # 다시 켜도 그린 것 씀
    assert v2.page(d["id"], 2, 360)[0] == 200


def test_view_html_phone_fit(tmp_path, monkeypatch):
    # 1.4.18+: fit=phone = 폰 폭 종이 사본을 인쇄 (원본 그대로 · 다른 보기 id). 늘 사본을 인쇄
    h = tmp_path / "보고서.html"
    h.write_bytes("<!doctype html><html lang=ko><head><meta charset=utf-8><title>t</title></head><body>안녕</body></html>".encode("utf-8"))
    got = []

    def fake_print(src, out, folder):
        got.append(Path(src).read_bytes())
        assert Path(src) != h and folder == h.parent
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument.new()
        doc.new_page(272, 454)
        doc.save(str(out))
        doc.close()
    monkeypatch.setattr(viewer, "print_html", fake_print)
    v = viewer.Viewer(_B(str(h)), tmp_path / "view")
    c1, d1 = v.open("claude:aaa", str(h))
    c2, d2 = v.open("claude:aaa", str(h), True)
    assert c1 == c2 == 200 and d1["id"] != d2["id"] and got[0] == h.read_bytes()
    t = got[1]
    assert t.startswith(b"<!doctype html><html lang=ko><head><style>@page{size:96mm 160mm") and "안녕".encode("utf-8") in t and h.read_bytes().count(b"@page") == 0
    assert v.open("claude:aaa", str(h), True)[1]["id"] == d2["id"]          # 두 번째는 그린 것 씀
    assert len(got) == 2


def test_view_routes(pdf, tmp_path):
    from hermes import gate
    b = _B(str(pdf))
    b.viewer = viewer.Viewer(b, tmp_path / "view")
    code, d = gate.api_get(b, "/api/view", {"sid": "claude:aaa", "path": str(pdf)})
    assert code == 200
    code, img = gate.api_get(b, "/api/view/page", {"id": d["id"], "n": "1", "w": "720"})
    assert code == 200 and isinstance(img, bytes)
    with pytest.raises(ValueError):
        gate.api_get(b, "/api/view", {"sid": "나쁜 id!", "path": str(pdf)})


# ── PC 앱 질문 창 (데스크톱 앱 세션의 AskUserQuestion) ──

def _jl(path, *recs):
    import json
    with open(path, "a", encoding="utf-8") as f:
        for r in recs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def _asked(entry="claude-desktop"):
    return {"type": "assistant", "entrypoint": entry, "cwd": "C:\\w",
            "message": {"role": "assistant", "stop_reason": "tool_use", "content": [
                {"type": "tool_use", "id": "toolu_1", "name": "AskUserQuestion", "input": QS}]}}


def test_history_app_pend(tmp_path):
    from hermes.agents import claude_history as ch
    d = tmp_path / "projects" / "C--w"
    d.mkdir(parents=True)
    p = d / "s1.jsonl"
    _jl(p, {"type": "user", "cwd": "C:\\w", "message": {"role": "user", "content": "골라 줘"}}, _asked())
    assert ch.info(p)["pend"] == {"tid": "toolu_1", "questions": QS["questions"]}
    _jl(p, {"type": "user", "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": "toolu_1", "content": "answered"}]}})
    assert ch.info(p)["pend"] is None                          # 답이 옴
    q = d / "s2.jsonl"
    _jl(q, {"type": "user", "cwd": "C:\\w", "message": {"role": "user", "content": "골라 줘"}}, _asked("sdk-cli"))
    assert ch.info(q)["pend"] is None                          # 뇌가 돌린 차례 = permit 쪽


def test_app_plan():
    from hermes import appask
    got = appask.plan(QS["questions"], {"어느 안?": "1안", "색?": "빨강, 파랑"})
    assert got == [{"q": "어느 안?", "multi": False, "names": ["1안 가"], "labels": ["1안"]},
                   {"q": "색?", "multi": True, "names": ["빨강", "파랑"], "labels": ["빨강", "파랑"]}]
    assert appask.plan(QS["questions"], {"어느 안?": "9안", "색?": "빨강"}) is None


def test_app_ask_state_answer():
    from hermes import appask
    from hermes.config import Config
    from hermes.sessions import Brain
    from tests.test_sessions import Fake
    pend = {"tid": "toolu_1", "questions": QS["questions"]}
    a = Fake("claude", rows=[{"id": "s1", "title": "t", "state": "done", "text": "", "ask": "", "age": 0, "pend": pend}])
    a.app_ask = lambda sid: pend if sid == "s1" else None
    jobs, gate = [], threading.Event()

    def run(job):
        jobs.append(job)
        gate.wait(2)
        return "OK" if len(jobs) == 1 else "ERR opt1"
    apps = appask.AppAsk(run=run, find=lambda cid: "local_x", on=True, alive=lambda: True, idle=lambda: 999,
                         locked=lambda: False)                    # PC 화면이 잠겨 있어도 시험은 됨
    b = Brain([a], Config({}), spawn=lambda f: f(), apps=apps)
    r = b.state()["sessions"][0]
    rid = r["req"]["id"]
    assert r["state"] == "question" and r["req"]["kind"] == "ask" and rid == "claude:s1:a-" + appask.tag("toolu_1")
    assert "pend" not in r
    assert b.answer({"id": rid, "answers": {"어느 안?": "9안", "색?": "빨강"}})[0] == 400
    assert b.answer({"id": "claude:s1:a-ffffff", "answers": {}})[0] == 409
    assert b.answer({"id": rid, "answers": {"어느 안?": "2안", "색?": "파랑"}}) == (200, {"ok": True, "error": None})
    assert b.answer({"id": rid, "answers": {"어느 안?": "2안", "색?": "파랑"}})[1]["error"] == appask.BUSY
    assert b.state()["sessions"][0]["state"] == "working"     # 넣는 중
    gate.set()
    wait_until(lambda: not apps._busy)
    assert jobs[0]["url"] == "claude://claude.ai/epitaxy/local_x" and jobs[0]["qs"][1]["labels"] == ["파랑"]
    assert b.state()["sessions"][0]["state"] == "working"     # 기록에 답이 찍힐 때까지
    apps.clock = lambda: time.monotonic() + appask.SENT_S + 1
    assert b.answer({"id": rid, "answers": {"어느 안?": "1안", "색?": "빨강"}})[0] == 200
    wait_until(lambda: not apps._busy)
    r = b.state()["sessions"][0]
    assert r["state"] == "question" and r["note"] == appask.ERRS["opt"]   # 못 누르면 이유 + 다시 고를 수 있게


# ── 펌웨어 · 옛 PC 쪽 (tower) 답 모양 ──

def test_fw_answer_shapes():
    from hermes.config import Config
    from hermes.sessions import Brain
    from tests.test_sessions import Fake
    a = Fake("claude", rows=[{"id": "1", "title": "t", "state": "done", "text": "답\n▸ 다음: 올려 둬 | 끝", "ask": "",
                              "age": 0, "next": ["올려 둬", "끝"]}])
    P = permit.Permits()
    b = Brain([a], Config({}), spawn=lambda f: f(), permits=P)
    nid = b.state()["sessions"][0]["req"]["id"]
    assert b.answer({"id": nid, "text": "올려 둬"})[0] == 200 and a.told == [("1", "올려 둬")]   # 다음 후보 = 말 걸기
    assert "req" not in b.state()["sessions"][0]
    a2 = Fake("claude", rows=[{"id": "1", "title": "t", "state": "done", "text": "", "ask": "", "age": 0, "next": ["가", "끝"]}])
    b2 = Brain([a2], Config({}), spawn=lambda f: f(), permits=P)
    nid = b2.state()["sessions"][0]["req"]["id"]
    assert b2.answer({"id": nid, "pc": True})[0] == 200 and "req" not in b2.state()["sessions"][0]   # 「끝」 = 닫기
    assert b2.answer({"id": "claude:1:zz-1", "pc": True})[1]["error"] == "이 세션은 기기에서 답해요"
    t, out, req = _ask(P, "claude:1")                     # 객관식에 말로 답 → 거절 + 그 말
    assert b2.answer({"id": req["id"], "text": "둘 다 아니고 3안"})[0] == 200
    t.join(2)
    assert out["r"]["behavior"] == "deny" and "둘 다 아니고 3안" in out["r"]["message"]


def test_app_ask_text_and_app_down():
    from hermes import appask
    from hermes.config import Config
    from hermes.sessions import Brain
    from tests.test_sessions import Fake
    one = {"tid": "toolu_2", "questions": QS["questions"][:1]}
    a = Fake("claude", rows=[{"id": "s1", "title": "t", "state": "done", "text": "", "ask": "", "age": 0, "pend": one}])
    a.app_ask = lambda sid: one
    jobs, up, idle = [], [True], [999]
    clock = [0.0]
    apps = appask.AppAsk(run=lambda job: jobs.append(job) or "OK", find=lambda cid: None, on=True,
                         alive=lambda: up[0], clock=lambda: clock[0], idle=lambda: idle[0])
    b = Brain([a], Config({}), spawn=lambda f: f(), apps=apps)
    rid = b.state()["sessions"][0]["req"]["id"]
    assert b.state()["sessions"][0]["req"]["pc"] is True
    assert b.answer({"id": rid, "text": "3안으로"})[0] == 200                  # 말로 답 = 직접 입력 칸
    wait_until(lambda: not apps._busy)
    assert jobs[0]["qs"] == [{"q": "어느 안?", "multi": False, "names": [], "labels": [], "own": "3안으로"}]
    assert appask.text_plan(QS["questions"], "가") is None                    # 질문 여럿 = 보기로
    up[0], clock[0] = False, 100.0                                              # 앱을 끔 → 질문 숨김
    assert "req" not in b.state()["sessions"][0]
    assert b.answer({"id": rid, "answers": {"어느 안?": "1안"}})[1]["error"] == appask.ERRS["noapp"]
    up[0], clock[0], idle[0] = True, 200.0, 5                                  # PC 를 쓰는 중 → 안 넘김
    st = b.state()["sessions"][0]
    assert st["req"]["id"] == rid and st["note"] == appask.IN_USE
    assert b.answer({"id": rid, "answers": {"어느 안?": "1안"}})[1]["error"] == appask.IN_USE
    assert len(jobs) == 1


def test_long_text_top_rows_full():
    from hermes.config import Config
    from hermes.sessions import Brain, FULL_ROWS, ROW_TEXT_N
    from tests.test_sessions import Fake
    long = "가" * 5000
    rows = [{"id": "s%d" % i, "title": "t", "state": "done", "text": long, "ask": "", "age": i} for i in range(FULL_ROWS + 2)]
    b = Brain([Fake("claude", rows=rows)], Config({}), spawn=lambda f: f())
    got = [r["text"] for r in b.state()["sessions"]]
    assert got[0] == long and got[FULL_ROWS - 1] == long
    assert got[FULL_ROWS] == long[:ROW_TEXT_N] + " …"


def test_app_ask_locked_pc(caplog):
    """PC 가 잠겨 있으면: 눌러 보고, 못 누르면 이유 = 잠김 (PC 에서 답하면 됨). 잠긴 채 넣은 결과는 기록에 남김."""
    from hermes import appask
    from hermes.config import Config
    from hermes.sessions import Brain
    from tests.test_sessions import Fake
    pend = {"tid": "toolu_3", "questions": QS["questions"][:1]}
    a = Fake("claude", rows=[{"id": "s1", "title": "t", "state": "done", "text": "", "ask": "", "age": 0, "pend": pend}])
    a.app_ask = lambda sid: pend
    outs, clock = ["ERR noq", "OK"], [0.0]
    apps = appask.AppAsk(run=lambda job: outs.pop(0), find=lambda cid: None, on=True, alive=lambda: True,
                         clock=lambda: clock[0], idle=lambda: 999, locked=lambda: True)
    b = Brain([a], Config({}), spawn=lambda f: f(), apps=apps)
    rid = b.state()["sessions"][0]["req"]["id"]
    caplog.set_level("INFO", logger="hermes.appask")
    assert b.answer({"id": rid, "answers": {"어느 안?": "1안"}})[0] == 200
    wait_until(lambda: not apps._busy)
    assert b.state()["sessions"][0]["note"] == appask.LOCKED
    clock[0] = appask.FAIL_S + 1
    assert b.answer({"id": rid, "answers": {"어느 안?": "1안"}})[0] == 200
    wait_until(lambda: not apps._busy)
    assert b.state()["sessions"][0]["state"] == "working"                     # 잠긴 채로도 눌렀으면 그대로 넣음
    assert sum("잠긴" in r.getMessage() for r in caplog.records) == 2
