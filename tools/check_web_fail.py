"""가상 기기 · 옆 칸 「안 될 때」 화면 검사 (개발용, 윈도우 파이썬 + Playwright, 창 없이 headless). 1.6.12
로그인이 풀림 · 알림을 눌러 옴 · 말이 안 들어감 · 못 읽음 같은 때, 무엇을 하면 되는지 그 자리에 보여야 함. 가짜 뇌 = tools/check_web_device.py 것.

  py tools/check_web_fail.py --out <캡처 폴더> [--sizes phone390,pc] [--only f1,f2]
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_web_device as cd  # noqa: E402
import check_web_walkie as w  # noqa: E402

A, B = w.A, w.B
ONLY = set()
OUT = [""]
SIDE = "(document.querySelector('.hd-side') || {innerText: ''}).innerText"
TEXT = "document.body.innerText"


def has(t, where=TEXT):
    return "%s.includes(%s)" % (where, json.dumps(t, ensure_ascii=False))


def fresh(pg, fx, run, path="/device?chat=1"):
    """새 상태 + 새로 고침 → 첫 칸."""
    fx.clear()
    fx.update(json.loads(run.fx0))
    w.walkie_state(fx)
    run.log.clear()
    pg.goto(run.base + path)
    run.wait("TABS.some(t => t.k === 'muse')", "세션 목록")


def f1(pg, fx, run, shot):
    """로그인 풀림: 이 PC = 명령 한 줄 · 8 자리를 덜 넣으면 그 자리에서 말함."""
    pg.route("**/api/**", lambda r: r.fulfill(status=401, content_type="application/json", body='{"error": "x"}'))
    run.offline = True
    pg.goto(run.base + "/device?chat=1")
    run.wait("!document.getElementById('locked').hidden", "잠금 화면")
    run.need(pg.evaluate(has(r"hermes-brain\bin\hermes.exe open")), "이 PC = 붙여 넣을 명령")
    pg.fill(".pinf input", "1234")
    pg.click(".pinf button[type=submit]")
    run.need(pg.evaluate(has("숫자 8 자리를 다 넣어 주세요")), "덜 넣은 숫자 = 그 자리에서 말함")
    shot("f1_locked")
    pg.unroute("**/api/**")
    run.offline = False


def f2(pg, fx, run, shot):
    """폰 알림을 누름 → 그 세션이 열림 · 주소는 깨끗하게."""
    fresh(pg, fx, run, "/device?chat=1&sid=" + B.replace(":", "%3A"))
    run.wait("tabNow().sid === %s" % json.dumps(B), "알림의 세션으로")
    run.need(pg.evaluate("location.search") == "", "주소에서 세션 번호를 지움")
    pg.evaluate("hvOpen(%s)" % json.dumps(A))
    run.need(pg.evaluate("tabNow().sid") == A, "열려 있는 화면이면 바로 옮김")


SCENES = [f1, f2]


def check(pg, fx, run, shot):
    run.fx0 = json.dumps(fx)

    def shot(tag):                                       # 화면 전체 (잠금 화면엔 기기 상자가 없음)
        pg.screenshot(path=str(Path(OUT[0]) / ("%s_%s.png" % (tag, run.name))), timeout=5000)
    for f in SCENES:
        if not ONLY or f.__name__ in ONLY:
            n = len(run.bad)
            try:
                f(pg, fx, run, shot)
            except Exception as e:
                run.bad.append("멈춤: %s" % str(e).splitlines()[0][:200])
            run.bad[n:] = ["%s %s" % (f.__name__, x) for x in run.bad[n:]]


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--only" in argv:
        i = argv.index("--only")
        ONLY.update(argv[i + 1].split(","))
        del argv[i:i + 2]
    OUT[0] = argv[argv.index("--out") + 1]
    w.check_walkie = check
    return w.main(argv)


if __name__ == "__main__":
    sys.exit(main())
