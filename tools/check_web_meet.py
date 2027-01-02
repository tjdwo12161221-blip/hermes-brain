"""회의 녹음을 일부러 끊어 보기 (1.6.3): 진짜 웹 서버 (빈 자료 폴더) + 크롬 가짜 마이크.

python tools/check_web_meet.py --out 폴더 [--only reload,offline,…]
녹음한 시간과 저장된 소리 길이를 견줌. 실패가 있으면 끝 코드 1. 마이크 · 화면은 가짜 (창 안 뜸).
"""
import argparse
import json
import sys
import tempfile
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
for _m in ("zeroconf",):                             # 안 쓰는 꾸러미 (기기 찾기) 가 없어도 돌게
    try:
        __import__(_m)
    except ImportError:
        sys.modules[_m] = types.SimpleNamespace(ServiceInfo=None, Zeroconf=None)
from hermes import devapps, gate, local, webapp  # noqa: E402
from hermes.config import Config  # noqa: E402
from hermes.permit import Permits  # noqa: E402

KEY = "k" * 43
ARGS = ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", "--autoplay-policy=no-user-gesture-required"]


class Brain:
    agents, devapps = {}, None

    def state(self):
        return {"v": "x", "now": time.time(), "sessions": []}

    def settings(self):
        return {}

    def __getattr__(self, k):
        if k.startswith("_"):
            raise AttributeError(k)
        return lambda *a, **kw: None


class Server:
    def __init__(self, tmp):
        self.tmp, self.port = tmp, 0
        self.up()

    def up(self):
        brain = Brain()
        cfg = Config(self.tmp / "c.json")
        self.apps = brain.devapps = devapps.Apps(brain, cfg, data=lambda: self.tmp / "data")
        g = self.tmp / "g"
        if not g.exists():
            gate.init(g, "192.0.2.9", 47620)
        ctx = types.SimpleNamespace(host=lambda: "192.0.2.9", port=lambda: 47620, mdns=lambda: "", fingerprint=lambda: "f" * 43,
                                    seen=dict, doctor=list)
        self.srv = local.serve(Permits(), "127.0.0.1", self.port, "k-local", web=webapp.Web(brain, cfg, g, ctx, key=KEY, apps=self.apps))
        self.port = self.srv.server_address[1]

    def down(self):
        self.srv.shutdown()
        self.srv.server_close()

    def cards(self):
        return [json.loads(f.read_text(encoding="utf-8")) for f in sorted((self.tmp / "data" / "recordings").glob("*.json"))]


class Case:
    def __init__(self, b, name, out):
        self.name, self.out, self.bad = name, out, []
        self.s = Server(Path(tempfile.mkdtemp(prefix="hermes_meet_")))
        self.base = "http://127.0.0.1:%d" % self.s.port
        self.c = b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, device_scale_factor=2)
        self.c.grant_permissions(["microphone"], origin=self.base)
        self.c.add_cookies([{"name": "hermes_web_%d" % self.s.port, "value": KEY, "url": self.base}])
        self.open()

    def open(self):
        p = self.p = self.c.new_page()
        p.on("pageerror", lambda e: self.bad.append("pageerror %s" % e))
        p.on("dialog", lambda d: d.accept())
        p.goto(self.base + "/device")
        self.tap()

    def tap(self):
        self.p.wait_for_timeout(500)
        self.p.evaluate("document.getElementById('start').click(); localStorage.setItem('helpSeen', '1'); stack.length = 1")

    def wait(self, js, timeout=8000):
        """wait_for_function 은 이 화면의 보안 규칙 (eval 금지) 에 막혀서 직접 물어봄."""
        end = time.time() + timeout / 1000
        while time.time() < end:
            if self.p.evaluate("!!(%s)" % js):
                return
            self.p.wait_for_timeout(100)
        raise TimeoutError("안 됨: " + js)

    def rec(self):
        self.p.evaluate("meetStart()")
        self.wait("!!meet && meet.n + meet.next > 0", timeout=8000)
        self.t0 = time.time()

    def net(self, on):
        """뇌를 끄고 켬 (이미 맺은 연결도 끊기게 브라우저 쪽도 같이)."""
        if on:
            self.s.up()
        else:
            self.s.down()
        self.c.set_offline(not on)

    def go(self, s):
        self.p.wait_for_timeout(s * 1000)

    def hold(self):
        """가운데 1.5 초 (H 를 누르고 있기) = 끝내기 (1.6.20)."""
        self.p.keyboard.down("h")
        self.p.wait_for_function("() => !XH.on", timeout=4000)
        self.p.keyboard.up("h")
        self.t1 = time.time()

    def shot(self, tag):
        self.p.screenshot(path=str(self.out / ("%s_%s.png" % (self.name, tag))))

    def need(self, ok, what):
        print("  %s %s" % ("OK " if ok else "틀림", what), flush=True)
        if not ok:
            self.bad.append(what)

    def done(self, lost=0.0, n=1, slack=1.2):
        """카드가 n 장 생기고, 소리 길이 = 녹음한 시간 − lost (± slack)."""
        for _ in range(60):
            if len(self.s.cards()) >= n and not list((self.s.tmp / "data" / "meet_parts").iterdir()):
                break
            time.sleep(0.25)
        cs = self.s.cards()
        size = sum(f.stat().st_size - 44 for f in (self.s.tmp / "data" / "recordings").glob("*.wav")) / 32000
        want = self.t1 - self.t0 - lost
        self.need(len(cs) == n and abs(size - want) <= slack,
                  "소리 %.1f 초 (있어야 할 %.1f) · 카드 %d · 빠진 곳 %s" % (size, want, len(cs), [c["miss"] for c in cs]))
        return cs


def plain(c):
    c.rec()
    c.go(5)
    c.need(c.p.evaluate("cur().v") == "meet" and c.p.evaluate("meet.node instanceof AudioWorkletNode"), "녹음 화면 · 소리 전용 줄")
    c.p.keyboard.press("Enter")
    c.go(0.5)
    c.need(c.p.evaluate("!!meet"), "짧게 눌러도 안 끝남")
    c.shot("rec")
    c.hold()
    c.need(not c.done()[0]["miss"], "빠진 곳 없음")
    c.need(c.p.evaluate("Object.keys(JSON.parse(localStorage.hermesMeets)).length") == 0, "폰에 남은 것 없음")


def offline(c):                                      # 뇌가 꺼졌다 켜짐 (업데이트) → 폰에 쌓았다가 올림
    c.rec()
    c.go(3)
    c.net(False)
    c.go(12)
    c.need("쌓아 둠" in c.p.evaluate("document.getElementById('meetNote').textContent"), "못 붙는다고 알림")
    c.shot("off")
    c.net(True)
    c.go(5)
    c.hold()
    c.need(not c.done()[0]["miss"], "빠진 곳 없음")


def offstart(c):                                     # 뇌가 꺼진 채로 시작
    c.net(False)
    c.rec()
    c.go(5)
    c.net(True)
    c.go(4)
    c.hold()
    c.done()


def offstop(c):                                      # 못 붙은 채 끝내고 화면까지 닫음 → 다시 열면 올라감
    c.rec()
    c.go(3)
    c.net(False)
    c.go(5)
    c.hold()
    c.go(1)
    c.p.close()
    c.net(True)
    c.open()
    c.done()


def reload(c):                                       # 화면이 새로 열림 → 이어서 녹음
    c.rec()
    c.go(5)
    c.p.close(run_before_unload=False)
    a = time.time()
    time.sleep(6)
    c.open()
    c.p.evaluate("0")
    c.p.reload()
    c.wait("cur().v === 'lst' && cur().k === 'meetcut'", timeout=8000)
    c.p.evaluate("document.getElementById('start').click()")
    c.p.evaluate("stack = [stack[0], {v: 'lst', k: 'meetcut', sel: 0}]; draw()")
    c.shot("cut")
    c.p.click("[data-meet=cut] button:has-text('이어서')")          # 맨 위 띠의 단추로
    c.wait("!!meet && meet.n > 0", timeout=8000)
    gap = time.time() - a
    c.go(4)
    c.hold()
    m = c.done(lost=gap, slack=2.6)[0]["miss"]       # 닫히는 순간의 마지막 조각 (2 초) 까지는 빠질 수 있음
    c.need(len(m) == 1 and abs(m[0]["s"] - gap) < 2.6, "빠진 곳이 적힘 (%.1f 초)" % gap)


def cutend(c):                                       # 화면이 새로 열림 → 여기까지로 끝내기
    c.rec()
    c.go(5)
    c.t1 = time.time()
    c.p.close(run_before_unload=False)
    c.open()
    c.p.reload()
    c.wait("cur().v === 'lst' && cur().k === 'meetcut'", timeout=8000)
    c.p.evaluate("meetCutGo(false)")
    c.done(slack=2.3)


def mic(c):                                          # 마이크가 뽑힘 → 저절로 다시 잡음
    c.rec()
    c.go(4)
    c.p.evaluate("meet.stream.getTracks().forEach(t => t.stop())")
    c.go(5)
    c.need(c.p.evaluate("!!meet && !meet.bad && meet.stream.getAudioTracks()[0].readyState === 'live'"), "마이크 다시 잡음")
    c.hold()
    c.done(slack=2)


def dead(c):                                         # 전화 등으로 소리 흐름이 멈춤 + 한동안 마이크를 못 엶
    c.rec()
    c.go(3)
    c.p.evaluate("window.gum = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices); "
                 "navigator.mediaDevices.getUserMedia = async () => { throw new DOMException('x', 'NotReadableError') }; audio.suspend(); 0")
    a = time.time()
    c.wait("meet.bad", timeout=6000)
    c.go(6)
    c.need(c.p.evaluate("!!document.querySelector('[data-meet=bad]')"), "맨 위 띠도 빨갛게")
    c.need("다시 잇는 중" in c.p.evaluate("document.getElementById('meetNote').textContent"), "멈췄다고 알림")
    c.shot("bad")
    c.p.evaluate("navigator.mediaDevices.getUserMedia = window.gum; 0")
    c.wait("!meet.bad", timeout=9000)
    gap = time.time() - a
    c.go(3)
    c.hold()
    m = c.done(lost=gap, slack=1.6)[0]["miss"]
    c.need(len(m) == 1 and abs(m[0]["s"] - gap) < 1.6, "빠진 곳이 적힘 (%.1f 초)" % gap)


def late(c):                                         # 뇌가 먼저 마무리해 버림 → 같은 녹음에 이어 붙임
    c.rec()
    c.go(5)
    c.s.apps.meet_finish(c.p.evaluate("meet.id"))
    c.go(4)
    c.hold()
    c.done()


def gone(c):                                         # 뇌에서 녹음이 없어짐 → 새 녹음으로 이어 감
    c.rec()
    c.go(4)
    c.s.apps.meet_finish(c.p.evaluate("meet.id"))
    for f in (c.s.tmp / "data" / "recordings").iterdir():
        f.rename(c.s.tmp / f.name)
    c.go(5)
    c.hold()
    c.done(lost=4, slack=2.3)


def tabs(c):                                         # 다른 탭을 열어도 도는 녹음을 안 건드림
    c.rec()
    c.go(3)
    p = c.c.new_page()
    p.goto(c.base + "/device")
    p.wait_for_timeout(4000)
    c.need(p.evaluate("!MEETS.cut && !MEETS.up.length"), "다른 탭은 손 안 댐")
    p.close()
    c.hold()
    c.done()


def leave(c):                                        # 기기만 있는 화면 · 녹음 중 「제어 앱」 = 안 나감 · 끝낸 뒤 = 나감 (1.6.4)
    c.need(c.p.evaluate("!document.querySelector('#hd-side').children.length && !document.querySelector('#hd-keys').children.length"), "기기만 보임")
    c.need(c.p.evaluate("document.documentElement.scrollWidth <= innerWidth"), "옆으로 안 넘침")
    c.shot("solo")
    c.p.set_viewport_size({"width": 1280, "height": 860})
    c.go(0.7)
    c.shot("solo_pc")
    c.p.set_viewport_size({"width": 390, "height": 844})
    c.rec()
    c.go(3)
    c.p.click("a:has-text('제어 앱')")
    c.go(1)
    c.need(c.p.evaluate("location.pathname") == "/device" and c.p.evaluate("!!meet"), "녹음 중엔 안 나감")
    c.shot("stay")
    c.hold()
    c.done()
    c.p.click("a:has-text('제어 앱')")
    c.p.wait_for_url(c.base + "/")
    c.go(1.5)
    c.shot("app")
    c.p.click("a:has-text('글로 대화')")
    c.p.wait_for_url("**/device?chat=1")
    c.p.wait_for_selector("[data-slot=session-panel]")
    c.need(True, "제어 앱 → 글로 대화 칸")


def filein(c):                                       # 1.6.5 폰 녹음 파일 가져오기 · 올리다 끊김 · 화면 닫힘
    import wave
    c.wait("tabNow().k === 'rec'")
    c.need(c.p.evaluate("itemKey(homeItems()[cur().sel])") == "#meet", "처음 고른 것 = 회의 녹음")
    f = c.s.tmp / "강남 회의.wav"
    with wave.open(str(f), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(16000)
        w.writeframes(bytes(range(256)) * 125 * 1000)              # 1000 초 · 32 MB
    (c.s.tmp / "메모.txt").write_text("x")
    c.p.keyboard.press("ArrowUp")
    c.go(0.4)
    c.need(c.p.evaluate("itemKey(homeItems()[cur().sel])") == "#in", "위 버튼 = 폰 녹음 가져오기")
    c.need(c.p.evaluate("getComputedStyle(document.querySelector('.recin.sel .tt')).color") != "rgb(255, 255, 255)", "고른 글자가 보임")
    c.shot("dev")
    c.p.keyboard.press("Enter")
    c.p.wait_for_url("**/#rec", timeout=5000)
    pick = "input[aria-label='녹음 파일']"
    c.p.wait_for_selector(pick, state="attached")
    c.go(0.6)
    c.shot("sheet")
    c.p.set_input_files(pick, str(c.s.tmp / "메모.txt"))
    c.p.wait_for_selector("text=소리 파일이 아니에요")
    slow = c.c.new_cdp_session(c.p)
    slow.send("Network.enable")
    lim = {"offline": False, "latency": 40, "downloadThroughput": -1, "uploadThroughput": 6_000_000}
    slow.send("Network.emulateNetworkConditions", lim)
    c.p.set_input_files(pick, str(f))
    part = c.s.tmp / "data" / "rec_in"
    size = lambda: max([x.stat().st_size for x in part.glob("*.part")] or [0])
    end = time.time() + 15
    while size() < 6_000_000 and time.time() < end:
        c.go(0.1)
    c.s.down()                                         # 뇌가 꺼짐
    slow.send("Network.emulateNetworkConditions", dict(lim, offline=True))
    c.p.wait_for_selector("text=다시 붙는 중", timeout=15000)
    a = size()
    c.shot("cut")
    c.need(0 < a < f.stat().st_size and not c.s.cards(), "끊긴 동안 %d MB 까지 그대로 · 카드 없음" % (a // 10 ** 6))
    c.s.up()
    slow.send("Network.emulateNetworkConditions", lim)
    end = time.time() + 20
    while size() <= a and time.time() < end:
        c.go(0.1)
    b = size()
    c.need(b > a, "붙으면 이어서 올라감")
    c.p.close()                                        # 화면이 닫힘 → 다시 열고 같은 파일
    time.sleep(1)
    kept = size()
    p = c.p = c.c.new_page()
    p.goto(c.base + "/#rec")
    p.wait_for_selector(pick, state="attached")
    first = []
    p.on("response", lambda r: first.append(r.json()["have"]) if "/api/rec/file" in r.url and not first else None)
    p.set_input_files(pick, str(f))
    p.wait_for_selector("text=녹음 칸에 넣었어요", timeout=30000)
    c.shot("ok")
    c.need(first and first[0] >= kept > 0, "다시 골라도 처음부터 안 함 (%s)" % first)
    L = c.s.cards()
    c.need(len(L) == 1 and L[0]["title"] == "강남 회의" and L[0]["dur"] == 1000, "카드 하나 · 이름 · 길이")
    c.need((c.s.tmp / "data" / "recordings" / L[0]["file"]).read_bytes() == f.read_bytes(), "소리가 한 바이트도 안 바뀜")
    p.click("a:has-text('기기에서 보기')")
    p.wait_for_url("**/device")
    c.tap()
    c.go(2)
    c.shot("card")
    c.need("강남 회의" in p.locator("#scr").inner_text(), "기기 녹음 칸에 보임")
    c.need(p.evaluate("!!homeItems()[cur().sel].meetItem"), "녹음 칸에 들어오면 「새 녹음」 이 골라져 있음")


def library(c):                                      # 1.6.6 녹음 목록: 듣기 · 이름 · 보내기 · 다시 보내기
    import wave
    b, told = c.s.apps.brain, []
    b.full = {}
    b.state = lambda: {"v": "x", "now": time.time(), "sessions": [
        {"id": "echo:%d" % i, "title": n, "state": "done"} for i, n in enumerate(("설계 검토", "이름이 아주 길어서 한 줄에 다 안 들어가는 세션 " * 2))]}
    b.send = lambda sid, text, **kw: told.append((sid, text)) or (200, {"ok": True, "how": "sent", "mid": 1, "error": None})
    d = c.s.tmp / "data" / "recordings"
    d.mkdir(parents=True, exist_ok=True)
    for i, (mid, st) in enumerate((("261223_090000", "ready"), ("261222_140000", "done"), ("261221_110000", "ready"))):
        if i < 2:
            with wave.open(str(d / ("회의 녹음_%s.wav" % mid)), "wb") as w:
                w.setnchannels(1), w.setsampwidth(2), w.setframerate(16000)
                w.writeframes(bytes(range(256)) * 125 * (300 if i else 10))      # 10 초 · 300 초 (9.6 MB)
        (d / (mid + ".json")).write_text(json.dumps({"id": mid, "kind": "회의", "at": "2026-12-%sT%s:00:00" % (mid[4:6], mid[7:9]), "status": st,
                                                     "dur": 300 if i else 10, "title": "", "miss": [{"at": 70, "s": 12}] if i else []}), encoding="utf-8")
    p = c.p
    p.goto(c.base + "/")
    p.click("button:has-text('녹음 목록')")
    p.wait_for_selector("text=12월 22일 14:00 회의")
    c.go(0.5)
    c.shot("list")
    c.need(p.locator("[aria-label$=듣기]").count() == 0 and p.locator("text=파일 없음").count() == 1, "접힌 목록 · 파일 없는 것 표시")
    p.click("button:has-text('12월 22일 14:00')")
    p.wait_for_selector("audio")
    a = "document.querySelector('audio')"
    p.evaluate(a + ".play()")
    c.wait(a + ".currentTime > 0.3")
    p.evaluate("%s.currentTime = 200" % a)                 # 가운데로 건너뛰기
    c.wait(a + ".currentTime > 200.3")
    c.need(abs(p.evaluate(a + ".duration") - 300) < 1, "소리가 나고 · 건너뛰어도 이어짐 · 길이")
    p.fill("[aria-label='녹음 이름']", "감리 회의")
    p.click("button:has-text('이름 저장')")
    p.wait_for_selector("text=이름을 바꿨어요")
    p.click("[aria-label='보낼 세션']")
    p.click("[role=option]:has-text('설계 검토')")
    p.click("button:text-is('보내기')")
    p.wait_for_selector("text=보냈어요")
    c.go(0.4)
    c.shot("open")
    c.need(len(told) == 1 and told[0][0] == "echo:0" and "감리 회의" in told[0][1] and "빠진 곳" in told[0][1], "그 세션에 이름 · 경로가 감")
    c.need(p.locator("button:text-is('다시 보내기')").count() == 1, "보낸 뒤 = 다시 보내기")
    c.need(p.evaluate("document.documentElement.scrollWidth <= innerWidth"), "옆으로 안 넘침")


def auto(c):                                         # 1.6.7 저절로 받기: 폴더 켜기 · 통화 받기 · 목록 거르기
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from tests.test_v167 import m4a
    c.s.apps.brain.full = {}
    d = c.s.tmp / "phone"
    (d / "Call").mkdir(parents=True)
    (d / "옛것.m4a").write_bytes(m4a(5))
    p, w = c.p, c.s.apps.phone
    p.goto(c.base + "/#rec")
    sw = p.locator("[role=switch][aria-label='저절로 받기']")
    sw.click()
    p.wait_for_selector("text=폴더를 먼저 적어 주세요")
    box = p.locator("[aria-label='폰 녹음이 들어오는 폴더']")
    box.fill(str(d / "없음"))
    sw.click()
    p.wait_for_selector("text=그 폴더가 없어요")
    c.need(box.input_value() == str(d / "없음") and sw.get_attribute("aria-checked") == "false", "틀린 폴더 = 안 켜짐 · 적은 글 그대로")
    c.shot("off")
    box.fill('"%s"' % d)                                    # 탐색기 「경로로 복사」 = 따옴표가 붙음
    sw.click()
    p.wait_for_selector("text=지켜보는 폴더")
    for i in range(60):
        (d / "Call" / ("통화 예시 과장님%d_261222_14%02d00.m4a" % (i, i))).write_bytes(m4a(65 + i, b"z" * i))
    (d / "현장 회의.m4a").write_bytes(m4a(3600))
    w.scan(), w.scan()
    c.need(len(c.s.cards()) == 61, "새로 온 61 개만 (옛것 빼고)")
    p.reload()
    p.wait_for_selector("text=마지막으로 받음")
    c.go(0.4)
    c.shot("on")
    c.need(p.evaluate("document.documentElement.scrollWidth <= innerWidth"), "옆으로 안 넘침")
    p.goto(c.base + "/#recs")
    p.reload()
    p.wait_for_selector("text=11개 더 보기")
    c.go(0.4)
    c.shot("all")
    p.click("button:text-is('11개 더 보기')")
    c.need(p.locator("button[aria-expanded]:has-text('통화 ·')").count() == 60, "더 보기 = 전부")
    p.click("button:text-is('녹음만')")
    c.need(p.locator("button[aria-expanded]:has-text('현장 회의')").count() == 1 and p.locator("button[aria-expanded]:has-text('통화 ·')").count() == 0, "녹음만")
    p.goto(c.base + "/device")
    c.tap()
    c.go(2)
    c.shot("dev")


CASES = {f.__name__: f for f in (plain, offline, offstart, offstop, reload, cutend, mic, dead, late, gone, tabs, leave, filein, library, auto)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--only", default=",".join(CASES))
    a = ap.parse_args()
    from playwright.sync_api import sync_playwright
    out, bad = Path(a.out), 0
    out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True, args=ARGS)
        for n in a.only.split(","):
            print("== " + n, flush=True)
            c = None
            try:
                c = Case(b, n, out)
                CASES[n](c)
            except Exception as e:
                (c.bad if c else []).append(str(e))
                print("  멈춤 %s" % str(e)[:400], flush=True)
                bad += not c
            if c:
                bad += len(c.bad)
                [print("  !! " + x[:300]) for x in c.bad]
                c.c.close()
        b.close()
    print("합계: 문제 %d 건" % bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
