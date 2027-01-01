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


TA = "[data-slot=prompt-input] textarea"
VAL = "document.querySelector('[data-slot=prompt-input] textarea').value"


def pick(pg, run, sid):
    pg.evaluate("HermesDevice.select(%s)" % json.dumps(sid))
    run.wait("HermesDevice.snapshot().current === %s" % json.dumps(sid), "세션 고름")


def say(pg, text):
    pg.fill(TA, text)
    pg.press(TA, "Enter")


def bar_then(pg, run):
    """3 초 보내기 막대가 뜬 뒤 바로 보냄."""
    run.wait("!!HermesDevice.snapshot().pending", "보내기 막대")
    pg.evaluate("HermesDevice.flush()")


def f3(pg, fx, run, shot):
    """위험 명령: 옆 칸에선 허용이 안 됨 → 그 자리에 까닭 · 기기로 가기 (눌러도 아무 일 없는 단추는 없음)."""
    fresh(pg, fx, run)
    w.ask_on(fx, B, w.DANGER)
    pick(pg, run, B)
    run.wait("!!document.querySelector('[data-slot=prompt-card]')", "허락 카드")
    run.need(pg.evaluate(has("위험한 명령이에요", SIDE)) and pg.evaluate(has("1.5초", SIDE)), "위험 명령 = 기기에서 누르라는 말")
    run.need(pg.locator("[data-slot=prompt-card] button", has_text="허용").count() == 0, "안 먹는 허용 단추 없음")
    run.need(pg.locator("[data-slot=prompt-card] button", has_text="거부").count() == 1, "거부는 여기서 됨")
    shot("f3_danger")


def f4(pg, fx, run, shot):
    """질문이 떠 있는데 글을 보냄 → 왜 안 가는지 · 쓴 글은 그대로."""
    fresh(pg, fx, run)
    w.ask_on(fx, B, w.ASK1)
    pick(pg, run, B)
    run.wait("!!document.querySelector('[data-slot=prompt-card]')", "질문 카드")
    say(pg, "부록으로 하자")
    run.wait(has("위 선택지에 먼저 답해 주세요", SIDE), "먼저 답하라는 말")
    run.need(pg.evaluate(VAL) == "부록으로 하자", "쓴 글이 남아 있음")
    shot("f4_ask_text")


def f5(pg, fx, run, shot):
    """뇌가 거절 → 글이 칸으로 돌아옴 + 까닭 · 취소 = 글이 돌아옴 · 끊김 → 못 보낸 말 N."""
    fresh(pg, fx, run)
    pick(pg, run, A)
    fx["POST /api/tell"] = {"ok": False, "error": "세션이 닫혔어요"}
    say(pg, "표를 두 줄로 줄여 줘")
    bar_then(pg, run)
    run.wait("%s === '표를 두 줄로 줄여 줘'" % VAL, "거절된 글이 칸으로 돌아옴")
    run.wait(has("못 보냈어요 · 세션이 닫혔어요", SIDE), "못 보낸 까닭")
    shot("f5_refused")
    fx["POST /api/tell"] = {"ok": True, "how": "sent", "mid": "m8"}
    pg.press(TA, "Enter")
    run.wait("!!HermesDevice.snapshot().pending", "막대")
    run.wait("%s === ''" % VAL, "보내는 동안 칸은 빔")
    pg.evaluate("HermesDevice.cancel()")
    run.wait("%s === '표를 두 줄로 줄여 줘'" % VAL, "취소한 글이 칸으로 돌아옴")
    run.offline = True
    pg.route("**/api/tell", lambda r: r.abort())
    pg.press(TA, "Enter")
    bar_then(pg, run)
    run.wait(has("못 보낸 말 1", SIDE), "끊겨서 쌓아 둔 말 수")
    shot("f5_kept")
    pg.unroute("**/api/tell")
    run.offline = False
    run.wait("!%s" % has("못 보낸 말 1", SIDE), "다시 붙으면 보내고 줄이 사라짐", 8000)


LONG = ("외벽 마감을 판넬로 유지할지, 아니면 이번에 나온 세 가지 대안 가운데 하나로 바꿀지 골라 주세요. 판넬은 공사비가 그대로이고, "
        "타일은 1 층만 바꾸는 안이라 공사비가 조금 늘어요. 도장은 가장 싸지만 5 년마다 다시 칠해야 해요. 어느 쪽으로 도면을 고칠까요?")


def f6(pg, fx, run, shot):
    """긴 질문 = 끝까지 보임 (두 줄에서 안 잘림)."""
    fresh(pg, fx, run)
    r = json.loads(json.dumps(w.ASK1))
    r["id"], r["questions"][0]["q"], r["questions"][0]["header"] = "claude2:bbb:t61-1", LONG, "외벽"
    w.ask_on(fx, B, r)
    pick(pg, run, B)
    run.wait("!!document.querySelector('[data-slot=prompt-card]')", "질문 카드")
    run.need(pg.evaluate("[...document.querySelectorAll('[data-slot=prompt-card] *')].every(e => getComputedStyle(e).webkitLineClamp === 'none')"),
             "질문 글을 줄 수로 자르지 않음")
    shot("f6_long_ask")


def f7(pg, fx, run, shot):
    """쓰던 글은 세션마다 따로."""
    fresh(pg, fx, run)
    pick(pg, run, A)
    pg.fill(TA, "A 에 쓰던 글")
    pick(pg, run, B)
    run.need(pg.evaluate(VAL) == "", "다른 세션 = 빈 칸")
    pick(pg, run, A)
    run.need(pg.evaluate(VAL) == "A 에 쓰던 글", "돌아오면 쓰던 글 그대로")


def f8(pg, fx, run, shot):
    """새 세션이 안 생김 → 20 초 뒤 글을 돌려주고 볼 곳을 말함."""
    pg.add_init_script("{ const s = window.setTimeout; window.setTimeout = (f, ms, ...a) => s(f, ms === 20000 ? 700 : ms, ...a) }")
    fresh(pg, fx, run)
    fx["POST /api/new"] = {"ok": True}
    pg.click("[data-slot=session-panel] [data-sid='']")
    say(pg, "견적표 만들어 줘")
    run.wait(has("아직 안 열렸어요", SIDE), "안 열렸다는 말")
    run.need(pg.evaluate(VAL) == "견적표 만들어 줘", "새 세션 글을 돌려줌")
    shot("f8_new_late")


def f9(pg, fx, run, shot):
    """번호 목록 사이에 글이 끼어도 번호가 이어짐."""
    fresh(pg, fx, run)
    fx["GET /api/session"][A]["feed"][0] = {"me": "차례 알려 줘", "items": [{"t": "1. 먼저\n\n설명 한 줄\n\n2. 다음\n\n또 설명\n\n3. 끝", "final": True}]}
    pg.reload()
    run.wait("document.querySelectorAll('[data-slot=rich-text] ol').length >= 3", "번호 목록 셋")
    run.need(pg.evaluate("[...document.querySelectorAll('[data-slot=rich-text] ol')].slice(-3).map(o => o.start).join()") == "1,2,3", "번호 = 1 · 2 · 3")


def f10(pg, fx, run, shot):
    """대화를 못 읽음 → 그렇게 말하고 다시 읽기."""
    run.offline = True
    pg.route("**/api/session?**", lambda r: r.fulfill(status=500, content_type="application/json", body="{}"))
    fresh(pg, fx, run)
    s = w.sess(fx, A)
    s.update(ask="", text="", state="done", outbox=[])
    w.bump(fx, "f10")
    pick(pg, run, A)
    run.wait(has("대화를 못 읽었어요", SIDE), "못 읽었다는 말")
    run.need(not pg.evaluate(has("아직 대화가 없어요", SIDE)), "없다고 하지 않음")
    shot("f10_feed_fail")
    pg.unroute("**/api/session?**")
    run.offline = False
    pg.click("[data-slot=session-panel] button:has-text('다시 읽기')")
    run.wait("!!document.querySelector('[data-slot=bubble]')", "다시 읽으면 대화가 나옴")


def f11(pg, fx, run, shot):
    """PC 세션 목록을 못 읽음 → 「모두 보이는 중」 이라고 하지 않음."""
    fresh(pg, fx, run)
    run.offline = True
    pg.route("**/api/pc/sessions", lambda r: r.fulfill(status=500, content_type="application/json", body='{"error": "x"}'))
    pg.click("[aria-label='PC 세션 더하기']")
    run.wait(has("목록을 못 읽었어요"), "못 읽었다는 말")
    run.need(not pg.evaluate(has("모두 기기에 보이는 중")), "모두 보인다고 하지 않음")
    shot("f11_add_fail")
    pg.unroute("**/api/pc/sessions")
    run.offline = False


def f12(pg, fx, run, shot):
    """멈춘 세션 = 탭에 빨간 점 · 낱말은 「답 기다림」 하나로."""
    fresh(pg, fx, run)
    s = w.sess(fx, B)
    s.update(state="stalled", note="한도를 다 썼어요", req=None)
    w.bump(fx, "f12")
    pick(pg, run, A)
    run.wait("!!document.querySelector('[data-sid=\"%s\"] [data-dot=stalled]')" % B, "멈춘 세션 점")
    w.ask_on(fx, B, w.ASK1)
    run.wait(has("답 기다림 1", SIDE), "다른 세션 = 답 기다림 1")
    shot("f12_tabs")


def f13(pg, fx, run, shot):
    """PC 와 끊김 → 무엇을 볼지 · 상태는 끊기기 전 것이라고."""
    fresh(pg, fx, run)
    s = w.sess(fx, A)
    s.update(state="working", since=30, req=None)
    w.bump(fx, "f13")
    pick(pg, run, A)
    run.offline = True
    pg.route("**/api/**", lambda r: r.abort())
    run.wait(has("PC 와 끊겼어요 · PC 가 켜져 있는지 봐 주세요", SIDE), "끊겼을 때 볼 곳", 16000)
    run.need(pg.evaluate(has("끊기기 전: 일하는 중", SIDE)), "상태 = 끊기기 전 것")
    shot("f13_off")
    pg.unroute("**/api/**")
    run.offline = False


def f14(pg, fx, run, shot):
    """여럿 고르기에서 0 개 → 누를 수 없고 까닭이 보임 · 질문 여럿은 고른 답 확인 → 보내기, 취소 = 확인 화면으로 (1.6.15)."""
    fresh(pg, fx, run)
    req = json.loads(json.dumps(fx["ask"]["req"]))
    w.ask_on(fx, B, req)
    pick(pg, run, B)
    run.wait("!!document.querySelector('[data-slot=ask-options]')", "질문 카드")
    pg.click("[data-slot=ask-options] button[data-option='0']")
    run.wait(has("2/2", SIDE), "둘째 질문")
    last = pg.locator("[data-slot=ask-options] > button").last
    run.need(last.is_disabled() and "하나 이상 골라 주세요" in last.inner_text(), "0 개 = 못 누름 + 까닭")
    shot("f14_zero")
    pg.click("[data-slot=ask-options] button[data-option='0']")
    pg.locator("[data-slot=ask-options] > button").last.click()
    rv = "!!document.querySelector(\"[data-slot=prompt-card][data-review='1']\")"
    run.wait(rv, "고른 답 확인")
    pg.wait_for_timeout(700)
    pg.click("[data-slot=prompt-card][data-review='1'] button:has-text('보내기')")
    run.wait("!!HermesDevice.snapshot().pending", "막대")
    pg.evaluate("HermesDevice.cancel()")
    run.wait(rv, "취소 = 고른 답 확인으로 (처음부터 다시 아님)")


def f15(pg, fx, run, shot):
    """2,000 자를 넘게 붙여 넣음 → 잘렸다고 말함 · 빈 글 칸은 흐리지 않음."""
    fresh(pg, fx, run)
    pick(pg, run, A)
    run.need(pg.evaluate("+getComputedStyle(document.querySelector('[data-slot=prompt-input] [data-slot=input-group]')).opacity") == 1, "빈 글 칸이 흐리지 않음")
    pg.fill(TA, "가" * 2300)
    run.wait(has("2,000자까지예요 · 뒤 300자가 잘렸어요", SIDE), "잘린 글자 수")
    run.need(pg.evaluate("%s.length" % VAL) == 2000, "앞 2,000 자")
    shot("f15_cut")


def f16(pg, fx, run, shot):
    """파일을 못 엶 → 어디서 보면 되는지 · 다시 열기."""
    fresh(pg, fx, run)
    fx["GET /api/session"][A]["feed"][0] = {"me": "보고서 줘", "items": [{"t": fx["doc"]["answer"], "final": True}]}
    pg.reload()
    run.wait("document.querySelectorAll('[data-slot=file-item]').length >= 2", "파일 줄")
    run.offline = True
    pg.locator("[data-slot=file-item][data-kind=html]").click()
    run.wait(has("PC 에서 직접 열어 주세요"), "PC 에서 열라는 말")
    shot("f16_view_fail")
    n = len([r for r in run.reqs if "/api/view?" in r["url"]])
    pg.click("[data-slot=doc-viewer] button:has-text('다시 열기')")
    pg.wait_for_timeout(400)
    run.need(len([r for r in run.reqs if "/api/view?" in r["url"]]) == n + 1, "다시 열기 = 다시 부름")
    run.offline = False


def f17(pg, fx, run, shot):
    """폰 탭 줄 = 글자 있는 단추 · 키 안내."""
    fresh(pg, fx, run)
    if run.name.startswith("phone"):
        run.need(pg.evaluate("document.querySelector('[data-slot=session-panel] [data-sid=\"\"]').innerText.trim()") == "새로", "＋ 새로")
        run.need(pg.evaluate("document.querySelector('[aria-label=\"PC 세션 더하기\"]').innerText.trim()") == "더하기", "더하기")
    shot("f17_tabs")
    run.need(pg.evaluate(has("짧게 = 글 입력칸", "(document.querySelector('[data-slot=key-guide]') || {innerText: ''}).innerText")), "글 칸이 있는 화면의 L1 안내")


def f18(pg, fx, run, shot):
    """끝내 못 들어간 말 (뇌 재시작 · PC 앱) = 까닭과 함께 보이고, 글 칸에 다시 넣거나 지움."""
    fresh(pg, fx, run)
    w.sess(fx, A)["outbox"] = [{"mid": "m7", "text": "끝나면 문서도 고쳐 줘", "at": 1, "st": "fail", "why": "PC 의 Collo 가 다시 켜져서 못 넣었어요"}]
    w.bump(fx, "f18")
    pick(pg, run, A)
    run.wait(has("PC 의 Collo 가 다시 켜져서 못 넣었어요", SIDE) + " && " + has("끝나면 문서도 고쳐 줘", SIDE), "못 넣은 말 + 까닭")
    run.wait(cd.scr_has("못 넣은 말 1"), "기기 화면에도")
    shot("f18_failed")
    pg.click("[data-slot=fail-list] button:has-text('글 칸에 넣기')")
    run.wait("%s === '끝나면 문서도 고쳐 줘'" % VAL, "글 칸으로")
    run.wait("true", "")
    run.need([json.loads(r["body"] or "{}").get("mid") for r in run.posts("/api/outbox/cancel")][-1:] == ["m7"], "목록에서 치움")


def quick(pg, ms, to):
    """긴 시간 하나만 짧게: setTimeout · AbortSignal.timeout 의 ms → to (기다림을 줄임)."""
    pg.add_init_script("""{ const s = window.setTimeout, a = AbortSignal.timeout.bind(AbortSignal);
        window.setTimeout = (f, ms, ...x) => s(f, ms === %d ? %d : ms, ...x); AbortSignal.timeout = ms => a(ms === %d ? %d : ms) }""" % (ms, to, ms, to))


def idle(pg, fx, run):
    """첫 세션 = 다 끝난 세션 (일하는 중이면 말한 뒤 「대기열에 / 멈추고 먼저」 를 물음)."""
    w.sess(fx, A).update(state="done", req=None, outbox=[])
    w.bump(fx, "idle")
    pick(pg, run, A)
    run.wait("HermesDevice.snapshot().tabs.find(t => t.id === %s).state === 'done'" % json.dumps(A), "끝난 세션")


def g1(pg, fx, run, shot):
    """말하기를 보내다 끊김 → 녹음을 버리지 않고 들고 있다가 다시 보냄."""
    fresh(pg, fx, run)
    idle(pg, fx, run)
    run.offline, n = True, len(run.posts("/api/voice"))
    pg.route("**/api/voice", lambda r: r.abort())
    run.hold("l", 1000)
    run.wait(cd.scr_has("녹음은 그대로 있어요"), "녹음을 들고 있다는 말")
    shot("g1_voice_kept")
    pg.unroute("**/api/voice")
    run.offline = False
    run.key("Enter", 300)
    run.wait("!!HermesDevice.snapshot().pending", "가운데 = 다시 보냄 → 막대", 8000)
    run.need(len(run.posts("/api/voice")) == n + 2, "같은 녹음을 한 번 더")


def g2(pg, fx, run, shot):
    """90 초를 넘게 누름 → 넘치기 전에 저절로 끊어 보냄 (전엔 413 으로 전부 잃음)."""
    quick(pg, 88000, 900)
    fresh(pg, fx, run)
    idle(pg, fx, run)
    n = len(run.posts("/api/voice"))
    pg.keyboard.down("l")
    run.wait("!!HermesDevice.snapshot().pending", "누른 채로 보내기 막대", 8000)
    run.need(len(run.posts("/api/voice")) == n + 1, "녹음은 한 번만")
    pg.keyboard.up("l")


def g3(pg, fx, run, shot):
    """보내는데 로그인이 풀려 있음 (401) → 버리지 않고 쌓아 두었다가 보냄."""
    fresh(pg, fx, run)
    pick(pg, run, A)
    run.offline = True
    pg.route("**/api/tell", lambda r: r.fulfill(status=401, content_type="application/json", body='{"error": "로그인이 필요해요"}'))
    say(pg, "표 정리해 줘")
    bar_then(pg, run)
    run.wait("HermesDevice.snapshot().kept === 1", "쌓아 둠")
    pg.wait_for_timeout(2600)
    run.need(pg.evaluate("HermesDevice.snapshot().kept") == 1, "다시 해 봐도 안 버림")
    pg.unroute("**/api/tell")
    run.offline = False
    run.wait("HermesDevice.snapshot().kept === 0", "로그인되면 보냄", 8000)


def g4(pg, fx, run, shot):
    """상태 읽기가 대답 없이 멈춤 → 시간이 지나면 다시 읽음 (전엔 화면이 그대로 굳음)."""
    quick(pg, 8000, 700)
    pg.add_init_script("""{ const f = window.fetch, hang = []; window.HANG = hang; window.fetch = (u, o) => !window.HOLD || !String(u).includes("/api/state") ? f(u, o)
        : new Promise((_, no) => { const h = { cut: false }; hang.push(h); if (o && o.signal) o.signal.addEventListener("abort", () => { h.cut = true; no(o.signal.reason) }) }) }""")
    fresh(pg, fx, run)
    pg.evaluate("window.HOLD = true")
    run.wait("HANG.length >= 2 && HANG[0].cut", "대답 없는 읽기를 끊음", 6000)


def g5(pg, fx, run, shot):
    """마이크 허락이 꺼져 있음 → 영어 오류 이름 대신 어디서 켜는지."""
    pg.add_init_script("navigator.mediaDevices.getUserMedia = () => Promise.reject(new DOMException('no', 'NotAllowedError'))")
    fresh(pg, fx, run)
    pick(pg, run, A)
    pg.keyboard.down("l")
    run.wait(cd.scr_has("마이크 허락이 꺼져 있어요"), "마이크 허락 안내")
    run.need(not pg.evaluate(cd.scr_has("NotAllowedError")), "영어 오류 이름 없음")
    shot("g5_mic")
    pg.keyboard.up("l")


def g6(pg, fx, run, shot):
    """조작 안내 = 화면보다 길어도 끝까지 넘겨 봄 · 다른 키 = 닫기 · 기기만 있는 화면엔 글 입력칸 얘기 없음."""
    fresh(pg, fx, run)
    pg.goto(run.base + "/device")
    run.wait(cd.scr_has("Hermes 디자인"), "기기 화면")
    pg.evaluate("stack.push({ v: 'help' }); draw()")
    run.need(not pg.evaluate(cd.scr_has("글 입력칸")), "기기만 있는 화면 = 글 입력칸 얘기 없음")
    shot("g6_help")
    last = "(() => { const r = [...document.querySelectorAll('#scr .help .hr')].pop().getBoundingClientRect(), b = document.querySelector('#scr').getBoundingClientRect(); return r.bottom <= b.bottom + 1 })()"
    for _ in range(12):
        if pg.evaluate(last):
            break
        run.key("ArrowDown", 120)
    run.need(pg.evaluate("!!document.querySelector('#scr .help')") and pg.evaluate(last), "끝 줄까지 넘겨 봄")
    run.key("Enter", 200)
    run.need(not pg.evaluate("!!document.querySelector('#scr .help')"), "다른 키 = 닫기")


def g7(pg, fx, run, shot):
    """녹음 상세 = 할 일이 한 화면에 다 보이면 처음부터 첫 줄을 골라 둠 · 재생처럼 보이던 「0:00」 없음."""
    fresh(pg, fx, run)
    card = fx["GET /api/state"]["recs"][0]
    pg.evaluate("openRec(%s); draw()" % json.dumps(card["id"]))
    run.wait("!!document.querySelector('#scr .choices .op.sel')", "첫 할 일이 골라져 있음")
    run.need(not pg.evaluate(cd.scr_has("0:00")), "0:00 없음")
    shot("g7_rec")
    run.key("ArrowDown", 200)
    run.need(pg.evaluate("[...document.querySelectorAll('#scr .choices .op')].findIndex(o => o.classList.contains('sel'))") in (0, 1), "아래 = 다음 할 일")


def g8(pg, fx, run, shot):
    """앱 칸 머리의 상태 알약이 맨 위 배터리 줄과 안 겹침."""
    fresh(pg, fx, run)
    run.key("Tab", 300)
    for _ in range(8):
        if pg.evaluate("tabNow().k === 'set'"):
            break
        run.key("ArrowRight", 250)
    run.wait("!!document.querySelector('#scr .hvhd .hvpill')", "설정 머리 알약")
    shot("g8_head")
    gap = pg.evaluate("document.querySelector('#scr .hvpill').getBoundingClientRect().top - document.querySelector('#scr .hvsb').getBoundingClientRect().bottom")
    run.need(gap >= 0, "알약과 배터리 줄 사이 %.1f" % gap)


SCENES = [f1, f2, f3, f4, f5, f6, f7, f8, f9, f10, f11, f12, f13, f14, f15, f16, f17, f18, g1, g2, g3, g4, g5, g6, g7, g8]


def check(pg, fx, run, shot):
    run.fx0 = json.dumps(fx)
    pg.set_default_timeout(6000)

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
