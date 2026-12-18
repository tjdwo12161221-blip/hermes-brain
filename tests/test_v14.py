"""1.4: 객관식 (AskUserQuestion) · 「▸ 다음」 후보 · 답 속 파일 보기."""
import threading

import pytest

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
        return {"id": sid, "feed": [{"items": [self.txt]}]} if sid == "claude:aaa" else None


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
