"""가상 기기 「답이 안 들어갔을 때」 누르기 검사 (개발용, 윈도우 파이썬 + Playwright, 창 없이 headless). 1.6.12
보낸 답을 뇌가 안 받거나 PC 앱에 못 넣으면 선택지가 다시 나와야 함 (전에는 새로 고칠 때까지 숨어 다시 답할 길이 없었음).
가짜 뇌 = tools/check_web_device.py 것.

  py tools/check_web_back.py --out <캡처 폴더> [--sizes phone390,pc]

보는 것: 1 뇌가 거절 → 선택지 다시 · 2 PC 앱에 넣다가 실패 (물음이 사라졌다 같은 번호로 다시) → 기기 · 옆 칸 둘 다 다시 ·
3 넣는 중을 못 보고 바로 실패 → 몇 초 뒤 다시 · 4 「못 보낸 말」 에서 답을 지움 → 다시 · 5 「보낼 말」 목록이 밀려도 고른 말만 취소.
CSP 위반 · 페이지 오류 0.
"""
import copy
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_web_device as cd  # noqa: E402
import check_web_walkie as w  # noqa: E402

A, B = w.A, w.B
OPTS = "document.querySelectorAll('#scr .hvopts .hvopt').length >= 2"
CARD = "!!document.querySelector('[data-slot=prompt-card] button[data-option]')"


def q(n):
    return dict(copy.deepcopy(w.ASK1), id="%s:a-back%d" % (B, n))


def check(pg, fx, run, shot):
    w.walkie_state(fx)
    s = w.sess(fx, B)
    pg.goto(run.base + "/device?chat=1")
    run.wait(cd.scr_has("Hermes 디자인"), "기기 첫 칸")
    run.key("ArrowRight", 500)

    def send(n):
        w.ask_on(fx, B, q(n))
        run.wait("(window.HermesDevice.snapshot().prompt || {}).rid === %s && %s" % (json.dumps(q(n)["id"]), OPTS), "%d 선택지" % n)
        run.key("Enter", 100)
        run.hold("Enter", w.HOLD_OK)
        pg.wait_for_timeout(300)

    # 1 거절
    fx["POST /api/answer"] = {"ok": False, "error": "PC 사용 중 · PC에서 답해 주세요"}
    send(1)
    run.need(len(run.posts("/api/answer")) == 1, "1 답을 보냄")
    run.wait(OPTS, "1 거절 뒤 선택지가 다시")
    shot("b1_refused")

    # 2 PC 앱에 넣는 중 → 실패 (같은 번호로 다시)
    fx["POST /api/answer"] = {"ok": True}
    send(2)
    s.pop("req")
    s.update(state="working", note="PC 앱에 넣는 중")
    w.bump(fx, "busy")
    pg.wait_for_timeout(2600)
    run.need(not pg.evaluate(OPTS), "2 넣는 중에는 선택지 없음")
    s.update(state="question", note="PC 잠겨서 앱에 못 넣음", req=dict(q(2), why="PC 잠겨서 앱에 못 넣음"))
    w.bump(fx, "fail")
    run.wait(OPTS, "2 앱에 못 넣은 뒤 기기 선택지가 다시")
    run.wait(CARD, "2 앱에 못 넣은 뒤 옆 칸 카드가 다시")
    run.need(pg.evaluate(cd.scr_has("PC 잠겨서 앱에 못 넣음")), "2 못 넣은 까닭이 기기 화면에")
    run.need(pg.evaluate("(document.querySelector('[data-slot=prompt-why]') || {}).innerText") == "PC 잠겨서 앱에 못 넣음", "2 못 넣은 까닭이 옆 칸에")
    shot("b2_app_failed")

    # 3 넣는 중을 못 봄 (물음이 계속 열려 있음)
    send(3)
    run.need(not pg.evaluate(OPTS), "3 보낸 바로 뒤엔 숨음")
    run.wait(OPTS, "3 열린 채 남은 물음은 다시", 14000)

    # 4 끊긴 사이 보낸 답을 지움
    run.offline = True
    pg.route("**/api/answer", lambda r: r.abort())
    send(4)
    run.wait("(document.querySelector('#scr .hvobx') || {innerText: ''}).innerText.includes('못 보낸 말 1')", "4 못 보낸 말 1")
    pg.evaluate("OUTQ.busy = true")                        # 다시 보내기를 멈춰 둠 (지우기만 봄)
    pg.unroute("**/api/answer")
    run.offline = False
    for _ in range(8):
        if pg.evaluate("!!document.querySelector('#scr .hvobx.sel')"):
            break
        run.key("ArrowDown", 150)
    run.key("Enter", 300)
    run.key("h", 400)
    run.need(pg.evaluate("OUTQ.list.length") == 0, "4 지움")
    run.wait(OPTS, "4 지운 뒤 선택지가 다시")
    pg.evaluate("OUTQ.busy = false")

    # 5 보낼 말 셋 → 둘째를 고름 → 첫째가 들어가 목록이 한 칸 밀림 → 길게 = 고른 말
    s.pop("req")
    s.update(state="working", note="일하는 중", outbox=[{"mid": "k%d" % i, "text": "할 말 %d" % i, "at": 1, "st": "queued"} for i in (1, 2, 3)])
    w.bump(fx, "three")
    run.wait(cd.scr_has("보낼 말 3"), "5 보낼 말 3")
    for _ in range(8):
        if pg.evaluate("!!document.querySelector('#scr .hvobx.sel')"):
            break
        run.key("ArrowDown", 150)
    run.key("Enter", 300)
    run.key("ArrowDown", 200)
    s["outbox"] = s["outbox"][1:]
    w.bump(fx, "shift")
    pg.wait_for_timeout(2600)
    shot("b5_shift")
    run.key("h", 500)
    c = [json.loads(r["body"])["mid"] for r in run.posts("/api/outbox/cancel")]
    run.need(c == ["k2"], "5 고른 말 (k2) 을 취소해야 하는데 %r" % c)


def main(argv=None):
    w.check_walkie = check
    return w.main(argv)


if __name__ == "__main__":
    sys.exit(main())
