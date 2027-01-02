"""가상 기기 「01/01 고른 12 가지」 누르기 검사 (개발용, 윈도우 파이썬 + Playwright, 창 없이 headless). 1.6.20
펌웨어와 같은 글 · 같은 시간 · 같은 조작인지 봄. 가짜 뇌 = tools/check_web_device.py 것.

  py tools/check_web_twelve.py --out <캡처 폴더> [--sizes phone390,pc] [--only t1,t8]

보는 것: 1 알림이 켠 화면 = 15 초 뒤 다시 끔 · 2 회의 녹음 끝 = 1.5 초 · 3 배터리 5 % · 4 끊긴 채 바꾼 설정 · 6 사진 한 장 = 길게 ·
7 게임 불러오기 = 두 번 · 8 말한 글 · 9 「보낼 말」 줄 길게 · 12 스친 L1.
5 (카드가 꽉 참) · 10 (와이파이 넣기) · 11 (새 판 받기) 은 실물에만 있는 화면이라 가상 기기에 없음.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_web_device as cd  # noqa: E402
import check_web_keys as ky  # noqa: E402
import check_web_walkie as w  # noqa: E402

A, B = w.A, w.B
ONLY = set()
SAID = "cur().v === 'voice' && cur().phase === 'said'"
TOAST = "toastT || ''"


def fresh(pg, fx, run, path="/device"):
    """새 상태 + 새로 고침 → 첫 세션 칸 (다 끝난 세션)."""
    fx.clear()
    fx.update(json.loads(run.fx0))
    w.walkie_state(fx)
    w.sess(fx, A).update(state="done", req=None, outbox=[])
    run.log.clear()
    pg.goto(run.base + path)
    run.wait("TABS.some(t => t.k === 'muse')", "세션 목록")
    pg.evaluate("(a) => { const i = TABS.findIndex(t => t.sid === a); stack = [stack[0]]; stack[0].tab = i; stack[0].sel = 0; draw() }", A)


def state(pg, fx, run, sid, **kw):
    """가짜 뇌의 세션 하나를 바꾸고 기기가 받을 때까지."""
    w.sess(fx, sid).update(**kw)
    w.bump(fx, "t")
    v = fx["GET /api/state"]["v"]
    run.wait("data && data.v === %s" % json.dumps(v), "새 상태 받음", 9000)


def say(run, ms=900):
    """L1 을 누른 채 말하고 뗌."""
    run.hold("l", ms)


def t1(pg, fx, run, shot):
    """알림이 켠 화면 = 15 초 뒤 다시 끔 · 그동안은 본 것이 아님 · 아무 키나 누르면 안 끔."""
    ks, ev = ky.Keys(pg), pg.evaluate
    fresh(pg, fx, run)
    state(pg, fx, run, A, state="working")
    ev("hvScreen()")
    run.need(ev("sleeping"), "화면 끔")
    state(pg, fx, run, A, state="done", note="새 답 하나")
    run.wait("!sleeping", "알림이 화면을 켬")
    left = ev("autoOff - Date.now()")
    run.need(13000 < left <= 15000, "15 초 뒤에 끔 (남은 %r ms)" % left)
    pg.wait_for_timeout(2300)                              # 본 것으로 적는 때 (hvSeenTick · 다음 상태) 를 지나게
    run.need(ev("unseen(find(%s))" % json.dumps(A)), "손을 안 댄 동안 = 아직 안 본 것")
    ev("autoOff = Date.now() + 200")
    run.wait("sleeping", "시간이 되면 다시 꺼짐", 3000)
    run.need(["새 답"] == ev("lockCards().filter(c => c[1].id === %s).map(c => c[0])" % json.dumps(A)) and ev("hvUnseen(%s)" % json.dumps(A)) == 1, "잠금 화면 「새 답」 카드에 남음")
    shot("1_lock_news")
    # 또 켜졌을 때: 아무 키나 누르면 안 끔 · 그때부터 본 것
    state(pg, fx, run, A, state="working")
    ev("alerted.clear()")
    state(pg, fx, run, A, state="done", note="새 답 둘")
    run.wait("!sleeping && autoOff > 0", "알림이 또 켬")
    ks.press("D")
    run.need(ev("autoOff") == 0, "아무 키나 누르면 안 끔")
    run.wait("!unseen(find(%s))" % json.dumps(A), "손을 대면 본 것", 4000)
    # 켜져 있던 화면 = 그대로 · 알림이 또 오면 그때부터 15 초
    ev("wakeScreen()")
    run.need(ev("autoOff") == 0, "켜져 있던 화면에 온 알림 = 안 끔")
    ev("hvScreen(); wakeScreen(); autoOff -= 9000; wakeScreen()")
    run.need(ev("autoOff - Date.now()") > 14000, "또 온 알림 = 그때부터 15 초")
    ks.press("kEsc", wait=300)
    run.need(ev("sleeping && autoOff === 0"), "위 키 = 바로 끔")
    ks.press("kEsc", wait=300)
    run.need(ev("!sleeping && autoOff === 0"), "손으로 켠 화면 = 안 끔")
    # 게임 중엔 안 끔
    ev("hvScreen(); wakeScreen(); gameStart('stars')")
    ev("autoOff = Date.now() - 1")
    pg.wait_for_timeout(1300)
    run.need(ev("!sleeping"), "게임 중 = 안 끔")
    ev("gameStop(true); autoOff = 0")


def t2(pg, fx, run, shot):
    """회의 녹음 끝내기 = 가운데 1.5 초 (빨간 막대) · 녹음 칸 빨간 단추 길게 = 짧게."""
    ks, ev = ky.Keys(pg), pg.evaluate
    fresh(pg, fx, run)
    stops = lambda: len(run.posts("/api/meet/stop"))       # noqa: E731
    n = stops()
    ks.press("D")                                          # 첫 누름 = 소리 (마이크) 가 열림
    ky.wk_go(run, "rec")
    ev("meetStart()")
    run.wait("!!meet && cur().v === 'meet' && !!meet.id", "회의 녹음 화면")
    run.wait("(document.getElementById('meetNote') || {}).innerText.includes('1.5초 누르면 끝')", "안내 = 1.5초 누르면 끝")
    ev("document.getElementById('meetLv').style.width = '60%'")
    run.need(ev("document.getElementById('meetLv').getBoundingClientRect().height") < 12, "소리 막대 = 얇은 줄 (키캡 모양이 안 붙음)")
    ks.press("C")
    run.need(ev("!!meet") and "1.5초" in ev(TOAST), "짧게 = 안 끝남 %r" % ev(TOAST))
    ks.down("C")
    pg.wait_for_timeout(700)
    run.need(ev("!!document.querySelector('#scr .mv .hvhb')"), "누르는 동안 빨간 막대")
    ev("clearTimeout(XH.on.tm)")                           # 찍는 사이 다 차지 않게
    shot("2_meet_bar")
    ks.up()
    run.need(ev("!!meet") and ev(TOAST) == "1.5초 눌러야 해요", "0.7 초 = 안 끝남 %r" % ev(TOAST))
    # 녹음 칸의 빨간 단추: 길게 = 녹음 화면을 엶 (짧게와 같음)
    ky.wk_go(run, "rec")
    ev("(() => { const its = homeItems(), i = its.findIndex(x => x.meetItem); stack[0].sel = i; stack[0].key = null; draw() })()")
    ks.press("C", 800)
    run.need(ev("cur().v") == "meet" and ev("!!meet"), "빨간 단추 길게 = 녹음 화면")
    ks.press("C", 1750, wait=600)
    run.need(not ev("!!meet") and stops() == n + 1, "1.5 초 = 끝 (stop %d)" % (stops() - n))


def t3(pg, fx, run, shot):
    """배터리 20 · 10 · 5 % 에 한 번씩."""
    ev = pg.evaluate
    fresh(pg, fx, run)
    got = lambda b, chg="false": ev("(() => { toastT = null; batSet(%s, %s); return toastT || '' })()" % (b, chg))   # noqa: E731
    ev("batWarn = 100")
    run.need(got(21) == "", "21 % = 말 없음")
    run.need(got(20) == "배터리 20%", "20 %")
    run.need(got(15) == "", "15 % = 또 안 말함")
    run.need(got(10) == "배터리 10% · 충전해 주세요", "10 %")
    run.need(got(5) == "배터리 5% · 충전해 주세요", "5 %")
    shot("3_bat5")
    run.need(got(4) == "", "4 % = 또 안 말함")
    run.need(got(26) == "" and got(3) == "배터리 3% · 충전해 주세요", "25 % 넘게 충전한 뒤 = 다시")
    got(26)
    ev("meet = {bad: '', q: [], live: {lines: []}}")
    t = got(5)
    ev("meet = null")
    run.need(t == "배터리 5% · 녹음이 곧 끊겨요", "회의 녹음 중 5 %% %r" % t)
    got(3, "true")
    run.need(ev("batWarn") == 100, "충전 중 = 다시 셈")


def t4(pg, fx, run, shot):
    """끊긴 채 바꾼 설정 · 고정 = 들고 있다가 붙으면 한 번에 · PC 가 거절 = PC 값으로."""
    ev = pg.evaluate
    fresh(pg, fx, run)
    posts = lambda: [json.loads(r["body"]) for r in run.posts("/api/settings")]   # noqa: E731
    ev("setSetting('zoom', 0.85)")
    pg.wait_for_timeout(300)
    run.need(posts() == [{"zoom": 0.85}], "붙어 있으면 바로 %r" % posts())
    run.offline = True
    pg.route("**/api/**", lambda r: r.abort())
    run.wait("!LINK.ok", "끊김", 9000)
    n = len(posts())
    ev("setSetting('zoom', 1.15); setSetting('sound', false); setSetting('zoom', 1.3); setSetting('pins', ['x1'])")
    pg.wait_for_timeout(300)
    run.need(len(posts()) == n and ev("S.zoom") == 1.3, "끊긴 동안 = 들고 있음")
    pg.unroute("**/api/**")
    run.offline = False
    run.wait("LINK.ok", "다시 붙음", 9000)
    pg.wait_for_timeout(500)
    run.need(posts()[n:] == [{"zoom": 1.3, "sound": False, "pins": ["x1"]}], "붙으면 마지막 값만 한 번에 %r" % posts()[n:])
    pg.wait_for_timeout(2500)
    run.need(len(posts()) == n + 1, "또 안 보냄")
    # 거절 = PC 값으로 되돌리고 한 번 알림
    run.offline = True
    pg.route("**/api/settings", lambda r: r.fulfill(status=400, content_type="application/json", body='{"ok": false, "error": "x"}'))
    ev("toastT = null; setSetting('zoom', 0.65)")
    run.wait("S.zoom === 1.3", "거절 = PC 값으로", 3000)
    run.need(ev(TOAST) == "설정을 못 바꿨어요 · PC 값으로 되돌려요", "거절 알림 %r" % ev(TOAST))
    shot("4_set_back")
    pg.unroute("**/api/settings")
    # 답이 502 (중계만 살아 있음) = 거절이 아니라 들고 있음
    pg.route("**/api/settings", lambda r: r.fulfill(status=502, content_type="application/json", body="{}"))
    ev("setSetting('zoom', 0.75)")
    pg.wait_for_timeout(400)
    run.need(ev("S.zoom") == 0.75, "502 = 되돌리지 않음")
    pg.unroute("**/api/settings")
    run.offline = False
    n = len(posts())
    run.wait("!SQ.zoom.wait && !SQ.zoom.n", "다음 상태를 받을 때 다시 보냄", 9000)
    run.need(posts()[-1] == {"zoom": 0.75}, "다시 보낸 값 %r" % posts()[n:])
    ev("setSetting('zoom', 1)")


def t6(pg, fx, run, shot):
    """사진 한 장 보내기 = 세션 줄을 0.7 초."""
    ks, ev = ky.Keys(pg), pg.evaluate
    fresh(pg, fx, run)
    photos = lambda: len([r for r in run.log if r["path"] == "/api/photo"])       # noqa: E731
    ev("""(async () => { const cv = document.createElement('canvas'); cv.width = 64; cv.height = 48; cv.getContext('2d').fillRect(0, 0, 64, 48);
          const ph = await galAdd(cv); stack = [stack[0], { v: 'photo', id: ph.id, sel: 0 }, { v: 'gsend', id: ph.id, sel: 0, note: '' }]; draw() })()""")
    run.wait("cur().v === 'gsend'", "세션 고르기")
    run.need(ev("(document.querySelector('#scr .camops .op.sel') || {}).innerText || ''").strip().endswith("길게"), "고른 줄 오른쪽에 「길게」")
    ks.press("C")
    run.need(photos() == 0 and ev(TOAST) == "길게 눌러야 해요", "짧게 = 안 보냄 %r" % ev(TOAST))
    ks.down("C")
    pg.wait_for_timeout(350)
    run.need(ev("!!document.querySelector('#scr .camops .op.sel .hvhb')"), "누르는 동안 파란 막대")
    ev("clearTimeout(XH.on.tm)")
    shot("6_photo_hold")
    ks.up()
    run.need(photos() == 0, "0.35 초 = 안 보냄")
    ks.press("C", 850, wait=900)
    run.need(photos() == 1 and ev("cur().v") == "photo", "0.7 초 = 보냄 (%d)" % photos())
    # QR 글 · 「더 보기」 = 짧게 그대로
    ev("toastT = null; stack = [stack[0], { v: 'gsend', qr: '글', sel: 0 }]; draw()")
    run.need(not ev("(document.querySelector('#scr .camops .op.sel') || {}).innerText || ''").strip().endswith("길게"), "QR 글 줄 = 「길게」 없음")
    ev("toastT = null; stack = [stack[0], { v: 'gsend', id: GAL.list[0].id, sel: 0, its: [{ t: '더 보기 · 3개', act: 'more', cls: 'sub' }] }]; draw()")
    ks.press("C")
    run.need(ev("cur().all === true"), "「더 보기」 = 짧게 그대로")


def t7(pg, fx, run, shot):
    """게임 불러오기 = 같은 줄을 두 번."""
    ev = pg.evaluate
    fresh(pg, fx, run)
    ev("gameStart('stars')")
    run.wait("!!game", "게임 켬")
    ev("""(() => { const g = game; window.__loads = 0; EMU = { quitGame() { window.__loads++ }, pauseGame() {}, resumeGame() {} }; g.slot = 1; g.keys = {};
          g.menu = { sel: 2, list: { kind: 'load', sel: 0, confirm: null, items: [{ slot: 1, x: { at: 1, state: true } }, { slot: 2, x: { at: 2, state: true } }] } }; menuShow(g) })()""")
    row = "(document.querySelector('.gm .glist .row.sel') || {}).innerText"
    ev("menuAct(game)")
    run.need(ev("window.__loads") == 0 and ev(row) == "지금 판은 사라져요 · 한 번 더", "한 번 = 묻기 %r" % ev(row))
    run.need(ev("document.querySelector('.gm .glist .row.sel').classList.contains('warn')") and "덮어" not in ev("menuHd(game)"), "주황 · 머리 글은 불러오기 그대로")
    shot("7_load_ask")
    ev("gpad('D', true); gpad('D', false)")
    run.need(ev("game.menu.list.sel") == 1 and "세이브 2" in ev(row), "줄을 옮기면 다시 처음부터 %r" % ev(row))
    ev("menuAct(game)")
    run.need(ev("window.__loads") == 0, "옮긴 줄도 한 번 = 묻기")
    ev("(() => { const g = game; g.rom = null; emuSave = async () => true; emuStart = async () => {}; emuAll = () => {}; return menuAct(g) })()")
    pg.wait_for_timeout(300)
    run.need(ev("window.__loads") == 1 and ev("game.slot") == 2, "같은 줄 두 번 = 불러옴")
    ev("EMU = null; gameStop(true)")


def t8(pg, fx, run, shot):
    """말한 글: 취소 · 「언제 넣을까」 에서 뒤로 = 글을 들고 돌아감."""
    ks, ev = ky.Keys(pg), pg.evaluate
    fresh(pg, fx, run)
    voice = fx["POST /api/voice"]["text"]
    tells = lambda: [cd.nocid(json.loads(r["body"])) for r in run.posts("/api/tell")]   # noqa: E731
    say(run)
    run.wait("!!pendingSend", "3 초 세는 중", 8000)
    ks.press("kVoice")
    run.need(ev(SAID) and not ev("!!pendingSend"), "취소 = 말한 글 화면")
    txt = ev("document.querySelector('#scr .vc').innerText")
    run.need("말한 글" in txt and voice in txt and "가운데 = 다시 넣기 · 뒤로 키 = 버리기" in txt, "말한 글 화면 글 %r" % txt)
    shot("8_said")
    ks.press("L")
    ks.press("R")
    run.need(ev(SAID), "좌우 = 안 버려짐")
    ev("HV.jump = %s; 0" % json.dumps(B))
    ks.press("kEsc", wait=300)
    ev("HV.jump = %s; 0" % json.dumps(B))
    ks.press("kEsc", wait=300)
    run.need(ev(SAID) and ev("cur().text") == voice, "화면을 껐다 켜도 남음")
    ks.press("C", wait=300)
    run.need(ev("!!pendingSend && pendingSend.text") == voice, "가운데 = 다시 넣기")
    pg.wait_for_timeout(cd.UNDO_S * 1000)
    run.need(tells() == [{"sid": A, "text": voice}], "한 번만 들어감 %r" % tells())
    # 아래 키 = 버리기
    say(run)
    run.wait("!!pendingSend", "3 초 세는 중", 8000)
    ks.press("kVoice")
    ks.press("kVoice")
    run.need(ev("stack.length") == 1 and not ev("!!pendingSend"), "아래 키 = 버리기")
    # 일하는 세션: 「언제 넣을까」 에서 뒤로 = 말한 글 → 가운데 = 다시 「언제 넣을까」
    state(pg, fx, run, A, state="working")
    say(run)
    run.wait("cur().v === 'lst' && cur().k === 'cut'", "언제 넣을까", 8000)
    ks.press("kVoice")
    run.need(ev(SAID), "뒤로 = 말한 글")
    ks.press("C", wait=300)
    run.need(ev("cur().k") == "cut", "가운데 = 다시 「언제 넣을까」")
    ks.press("kVoice", 600)
    run.need(ev(SAID), "아래 키 길게도 짧게와 같음 (말없이 안 버림)")
    ks.press("C", wait=300)
    ks.press("C", wait=300)
    run.need(ev("!!pendingSend"), "대기열에 → 3 초")
    ks.press("kVoice")
    run.need(ev(SAID), "그 3 초를 취소해도 말한 글")
    # 세션이 목록에서 빠짐 = 닫히고 알림
    st = fx["GET /api/state"]
    st["sessions"] = [s for s in st["sessions"] if s["id"] != A]
    w.bump(fx, "gone")
    run.wait("!find(%s)" % json.dumps(A), "세션이 빠짐", 9000)
    run.need(not ev(SAID) and ev(TOAST) == "세션이 빠져 말을 못 보냈어요", "닫히고 알림 %r" % ev(TOAST))


def t9(pg, fx, run, shot):
    """「보낼 말 N ›」 줄 길게 = 짧게와 같음 (멈추기 아님)."""
    ks, ev = ky.Keys(pg), pg.evaluate
    fresh(pg, fx, run)
    state(pg, fx, run, A, state="working", outbox=[{"mid": "m2", "text": "끝나면 문서도", "at": 1, "st": "queued"}])
    for _ in range(12):
        if ev("!!document.querySelector('#scr .hvobx.sel')"):
            break
        ks.press("D", wait=120)
    run.need(ev("!!document.querySelector('#scr .hvobx.sel')"), "보낼 말 줄 고름")
    ks.press("C", 800, wait=300)
    run.need(ev("cur().v === 'lst' && cur().k === 'outbox'") and not ev("!!pendingSend") and not run.posts("/api/stop"), "길게 = 목록 (멈추기 아님)")


def t12(pg, fx, run, shot):
    """「못 보냈어요」 · 「말한 글」 화면의 L1: 0.45 초를 넘겨야 새 말."""
    ks, ev = ky.Keys(pg), pg.evaluate
    fresh(pg, fx, run)
    keep = "cur().v === 'voice' && cur().phase === 'keep'"
    run.offline = True
    pg.route("**/api/voice", lambda r: r.abort())
    say(run, 1000)
    run.wait(keep, "못 보냈어요", 8000)
    ev("window.__buf = cur().buf; toastT = null; 0")
    for ms in (60, 250):
        ks.press("l1a", ms, wait=300)
        run.need(ev(keep) and ev("cur().buf === window.__buf") and not ev("rec") and not ev(TOAST), "스친 L1 (%d ms) = 옛 녹음 그대로 %r" % (ms, ev(TOAST)))
    ks.down("l1a")
    pg.wait_for_timeout(250)
    run.need(ev(keep), "0.45 초 전 = 화면 그대로")
    pg.wait_for_timeout(500)
    run.need(ev("cur().v === 'voice' && cur().phase === 'rec' && !!rec"), "0.45 초를 넘김 = 새로 말하기")
    run.need(ev("rec && Date.now() - rec.t") > 500, "누른 순간부터 담음")
    shot("12_take")
    pg.unroute("**/api/voice")
    run.offline = False
    ks.up(300)
    run.wait("!!pendingSend", "새 말이 들어감", 8000)
    ks.press("kVoice")
    run.need(ev(SAID), "말한 글 화면")
    ks.press("l1a", 200, wait=300)
    run.need(ev(SAID), "말한 글 화면도 스친 L1 = 그대로")
    ks.press("l1a", 900, wait=300)
    run.wait("!!pendingSend", "오래 = 새 말", 8000)
    ev("pendingSend = null; clearTimeout(send.t); clearInterval(send.i); draw()")


ALL = {"t1": t1, "t2": t2, "t3": t3, "t4": t4, "t6": t6, "t7": t7, "t8": t8, "t9": t9, "t12": t12}


def check(pg, fx, run, shot):
    run.fx0 = json.dumps(fx, ensure_ascii=False)
    for k, f in ALL.items():
        if ONLY and k not in ONLY:
            continue
        n = len(run.bad)
        try:
            f(pg, fx, run, shot)
        except Exception as e:
            run.bad.append("멈춤: %s" % str(e).splitlines()[0][:200])
            pg.mouse.up()
            pg.unroute_all()
            run.offline = False
        run.bad[n:] = ["%s %s" % (k, x) for x in run.bad[n:]]


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--only" in argv:
        i = argv.index("--only")
        ONLY.update(argv[i + 1].split(","))
        del argv[i:i + 2]
    w.check_walkie = check
    return w.main(argv)


if __name__ == "__main__":
    sys.exit(main())
