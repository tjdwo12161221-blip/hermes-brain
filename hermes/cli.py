"""hermes 명령.

  hermes setup              처음 한 번: 열쇠 · 방화벽 (UAC 창 한 번) · 로그온 자동 시작 · 확인
  hermes doctor [--hello]   확인 (--hello = 켜진 AI 에 안녕 한 번, 구독 조금 씀)
  hermes pair 이름 [--usb]  기기 짝 맞추기 (QR · 10 분 안에 첫 연결 · --usb = 굽기 파일)
  hermes unpair 이름        기기 끊기
  hermes devices            짝 맞춘 기기
  hermes run                뇌 켜기. 끄기 = Ctrl+C
  hermes open               PC 웹앱 열기 (상태 · 기기 더하기 · 세션 고르기 · 허락)
  hermes phone [off]        폰에서 웹앱 열기: 테일스케일로 내 기기끼리만 보이는 주소 만들기 · 끄기
hermes open --url         웹앱 키 든 주소만 찍기 (SSH 포트 전달로 폰에서 열 때, 남에게 보이지 않게)
  hermes update            새 판으로 (태그 단위 · 기기 펌웨어도 같이)
  hermes fw-fetch           기기 펌웨어 새 판만 받기
  hermes gemini on|off      제미나이 「묻지 않고 실행」 동의
  hermes echo on|off        시험용 따라 말하기 AI 켜고 끄기
  hermes gate-init          (1 차 방식) 열쇠 · 기기 하나 새로 + 굽기 파일
  hermes usb-done           굽기 끝: 토큰이 든 굽기 파일 지우기
"""
import getpass
import http.client
import json
import logging
import secrets
import sys
import threading
import time
import types
import webbrowser
from pathlib import Path

from . import (__version__, accounts, appask, config, consent, devfw, gate, local, mail, mdns, msgs, pair, permit, phone, plugins, setup,
               tg, update, viewer, phrases, pckey, webapp, webpush, winjob, winsetup)
from .agents import pc_hook
from .agents.claude_code import ClaudeCodeAgent
from .agents.echo import EchoAgent
from .agents.gemini_agy import GeminiAgyAgent
from .colors import Colors
from .sessions import Brain
from .titles import Titles

REPO_PLUGINS = Path(__file__).resolve().parent.parent / "plugins"
QR_S = 60
LAN_WAIT_S = 60                         # 켤 때 사내망 주소가 아직 없으면 기다리는 시간
OPEN_WAIT_S = 90                        # hermes open 이 뇌를 켜고 기다리는 시간 (사내망 주소를 60 초까지 기다릴 수 있음)
UPDATE_EVERY_S = 6 * 3600               # 웹앱 「새 판 있음」 다시 보는 간격 (깃허브에 실제로 묻는 건 하루 한 번)
log = logging.getLogger("hermes.cli")


def claude_agent(cfg, key="claude", permit_cfg=None):
    """클로드 계정 하나의 어댑터. key = "claude" (기본 계정 = 기본 폴더) · "claude2" … (설정의 dir 폴더).
    permit_cfg = 어댑터 key → 허락 도구 설정 파일 쓰개 (permit_writer), 없으면 허락 문 없음."""
    a = cfg.agent(key)
    ad = ClaudeCodeAgent(config.agent_store(key), config.work_dir(), timeout=int(cfg.get("turn_timeout_s") or 1800),
                           permit=permit_cfg(key) if permit_cfg else None, mode=cfg.get("claude_mode"), key=key,
                           claude_dir=None if key == "claude" else a.get("dir"), name=str(a.get("name") or ""),
                           hook=pc_hook.tell)
    pre = key + ":"
    ad.auto = lambda: ({x[len(pre):] for x in cfg.get("hidden_sessions") or [] if isinstance(x, str) and x.startswith(pre)}
                       if cfg.get("auto_sessions") else None)      # 저절로 띄우기 (1.6.2)
    return ad


def build_agents(cfg, permit_cfg=None):
    t = int(cfg.get("turn_timeout_s") or 1800)
    work = config.work_dir()
    return [claude_agent(cfg, k, permit_cfg) for k in ["claude"] + accounts.account_keys(cfg)] + [
        GeminiAgyAgent(config.agent_store("gemini"), work, consent=lambda: bool(cfg.agent("gemini").get("consent")), timeout=t),
        EchoAgent(config.agent_store("echo")),
    ]


def quiet_python():
    """허락 도구를 띄울 파이썬: 창이 안 뜨는 pythonw 가 있으면 그것."""
    exe = Path(sys.executable)
    w = exe.with_name("pythonw.exe")
    return str(w if w.exists() else exe)


def permit_writer(url, key):
    """어댑터 key (claude · claude2 …) → (어댑터 안 id → 그 세션 전용 허락 도구 설정 파일 경로, 클로드 --mcp-config 에 넘김)."""
    d = config.data_dir() / "permit"
    d.mkdir(parents=True, exist_ok=True)
    py = quiet_python()

    def for_agent(agent):
        def write(sid):
            name = sid if agent == "claude" else "%s_%s" % (agent, sid)
            p = d / ("%s.json" % name.replace(":", "_"))
            config.write_atomic(p, json.dumps({"mcpServers": {"hermes": {
                "command": py, "args": ["-I", "-m", "hermes.permit_mcp"],   # -I = 작업 폴더 · PYTHONPATH 무시
                "env": {"HERMES_LOCAL_URL": url, "HERMES_LOCAL_KEY": key, "HERMES_SID": "%s:%s" % (agent, sid)}}}}))
            return p
        return write
    return for_agent


def gate_host(cfg):
    """설정의 gate_host → 실제로 열 주소 ("lan" = 이 PC 의 사내망 주소)."""
    h = cfg.get("gate_host") or "lan"
    return gate.lan_ip() if h in ("lan", "0.0.0.0") else h


def update_watch(stop_ev, every=UPDATE_EVERY_S):
    """웹앱 표시용 새 판 정보 → 뒤에서 가끔만 (5 초마다 읽는 화면이 깃허브를 기다리지 않게)."""
    box = {"v": {"current": __version__, "latest": None, "newer": False}}

    def loop():
        while True:
            try:
                box["v"] = update.check()
            except Exception:
                log.exception("새 판 확인 실패")
            if stop_ev.wait(every):
                return
    threading.Thread(target=loop, daemon=True).start()
    return lambda: box["v"]


def start(cfg, host=None, port=None):
    """뇌 + PC 안 문 (허락 · 웹앱) + 기기 문 (+ mDNS) 을 켬 → (brain, server). 끌 때 stop(server)."""
    mem = types.SimpleNamespace(allow_all=False)       # 웹앱 「다 허용」 = 뇌 메모리에만 (다시 켜면 꺼짐)
    permits = permit.Permits(auto=lambda: mem.allow_all)
    key = secrets.token_urlsafe(24)
    loc = local.serve(permits, "127.0.0.1", int(cfg.get("web_port")), key)
    url = "http://127.0.0.1:%d" % loc.server_address[1]
    try:                                               # PC 앱 세션에 따로 붙인 MCP (reply_draft) 가 읽는 키 (자료 폴더 = 이 계정만)
        config.write_atomic(config.data_dir() / "local.key", key)
    except OSError:
        log.warning("local.key 를 못 썼어요")
    writer = permit_writer(url, key)
    agents = build_agents(cfg, writer)
    brain = Brain(agents, cfg, permits=permits, titles=Titles(config.data_dir() / "titles.json"), apps=appask.AppAsk(),
                  outbox_file=config.data_dir() / "outbox.json", colors=Colors(config.data_dir() / "colors.json"))
    brain.viewer = viewer.Viewer(brain, config.data_dir() / "view", lambda: cfg.get("view_servers"))    # 답 속 PDF · HTML · 그림 → 쪽 그림 (1.4)
    plugins.load([REPO_PLUGINS, config.data_dir() / "plugins"], brain)
    box = msgs.Msgs(brain)                             # 받은 말 · 답장 준비 (1.6.0)
    box.links = {"tg": tg.Tg(box), "mail": mail.Mail(box)}
    brain.msgs, loc.msgs = box, box
    gdir, data = config.gate_dir(), config.data_dir()
    gate.ensure_keys(gdir)
    lan = (host or cfg.get("gate_host") or "lan") == "lan"
    if lan:
        for _ in range(LAN_WAIT_S // 2):
            if gate.lan_ip() != "127.0.0.1":
                break
            time.sleep(2)
    srv = gate.serve(brain, gdir, host or cfg.get("gate_host") or "lan",
                     cfg.get("gate_port") if port is None else port, fw_dir=data / "fw", crash_dir=data / "crash")
    srv.closers = [loc]
    srv.stop_ev = threading.Event()
    addr = lambda: srv.server_address              # 주소가 바뀌면 기기 문이 옮겨 감 (1.6.8) → 그때그때 읽음
    push = webpush.Push(brain, data)                   # 폰 알림 (1.4.12): 구독한 폰에 멈춤 · 녹음 끊김만 (01/02)
    threading.Thread(target=push.loop, args=(srv.stop_ev,), name="hermes-push", daemon=True).start()
    web_key = webapp.load_key(data / "web.key")       # 웹앱 키: 자료 폴더 (이 계정만 읽음) 그대로, 웹앱 「키 새로 만들기」 로만 바뀜
    loc.web = webapp.Web(brain, cfg, gdir, types.SimpleNamespace(
        host=lambda: addr()[0], port=lambda: addr()[1], mdns=mdns.host_name, fingerprint=lambda: gate.fingerprint(gdir),
        seen=srv.seen_copy, fw=lambda: devfw.fw_summary(data / "fw"), crash_count=lambda: devfw.crash_count(data / "crash"),
        update=update_watch(srv.stop_ev),
        doctor=lambda: setup.doctor(cfg, list(brain.agents.values()), gdir=gdir, data=data, ws=winsetup, lan=addr()[:2]),
        net=lambda: winsetup.network_private() if winsetup else None),
        key=web_key, mem=mem, accounts=accounts.Accounts(           # 웹앱 계정 더하기 · 빼기
            make=lambda k: claude_agent(cfg, k, writer), used=lambda k: config.agent_store(k).parent.exists(),
            extra=lambda: [a.claude_dir() for a in brain.agents.values() if hasattr(a, "claude_dir")]),
        push=push, links=box.links)
    brain.devapps = loc.web.apps                       # 실물 기기 문도 같은 기기 앱 길 (1.4.23)
    brain.phrases = phrases.Phrases(cfg, lambda: [(a.claude_dir(), a.work) for a in list(brain.agents.values())
                                                  if hasattr(a, "claude_dir")])   # 자주 쓰는 말 (1.4.25)
    brain.pc_key = pckey.press                          # 발표 리모컨 (1.4.25)
    try:
        loc.web.apps.boot()                            # 처리 중에 꺼진 녹음 카드 · 남은 회의 조각
    except Exception:
        log.exception("녹음 카드 정리 실패")
    for ln in box.links.values():                      # 붙여 둔 텔레 · 메일 다시 받기 (뒤에서)
        try:
            ln.boot()
        except Exception:
            log.exception("받은 말 연결 켜기 실패")
    box_mdns = [None]

    def announce(ip):
        """사내망에 「여기 있어요」 (mDNS). 주소가 바뀌면 옛 알림을 내리고 새 주소로."""
        old, box_mdns[0] = box_mdns[0], None
        if old is not None:
            if old in srv.closers:
                srv.closers.remove(old)
            try:
                mdns.stop(old)
            except Exception:
                log.exception("옛 mDNS 알림 내리기 실패")
        if ip.startswith("127.") or ip == "0.0.0.0":
            return
        try:
            box_mdns[0] = mdns.advertise(mdns.host_name(), ip, srv.server_address[1], gate.fingerprint(gdir))
            srv.closers.append(box_mdns[0])
        except Exception:
            log.exception("mDNS 알리기 실패 (IP 로는 계속 됨)")

    announce(srv.server_address[0])
    if lan:
        gate.watch_lan(srv, srv.stop_ev, moved=announce)
    return brain, srv


def stop(srv):
    if hasattr(srv, "stop_ev"):
        srv.stop_ev.set()
    srv.shutdown()
    srv.server_close()
    for c in getattr(srv, "closers", []):
        try:
            if hasattr(c, "shutdown"):
                c.shutdown()
                c.server_close()
            else:
                mdns.stop(c)
        except Exception:
            log.exception("끄기 실패")


def show_qr(text, seconds=QR_S):
    """QR 을 작은 창에 띄우고 seconds 뒤 닫음. 파일로 남기지 않음 (토큰 · 비밀번호가 들어 있음)."""
    import segno
    import tkinter as tk
    data = segno.make(text, error="l", boost_error=False, encoding="utf-8").png_data_uri(scale=10, border=4).split(",", 1)[1]
    root = tk.Tk()
    root.title("Collo 짝 맞추기")
    root.attributes("-topmost", True)
    img = tk.PhotoImage(data=data)
    tk.Label(root, image=img).pack()
    note = tk.Label(root, font=("Malgun Gothic", 13))
    note.pack(pady=8)
    end = time.time() + seconds

    def tick():
        left = int(end - time.time())
        if left <= 0:
            root.destroy()
            return
        note.config(text="기기 카메라로 찍으세요 · %d 초" % left)
        root.after(500, tick)
    tick()
    root.mainloop()


def brain_at(port):
    """이 PC 의 그 포트에 누가 있나 → True 뇌 · False 다른 프로그램 · None 아무도 없음."""
    if setup.port_free("127.0.0.1", port):
        return None
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        c.request("GET", "/")
        return (c.getresponse().getheader("Server") or "").strip() == local.Handler.server_version
    except ConnectionRefusedError:                       # 윈도우가 막아 둔 포트 = 듣는 쪽 없음
        return None
    except (OSError, http.client.HTTPException):
        return False
    finally:
        c.close()


def wake(port):
    """뇌가 꺼져 있으면 (setup 바로 뒤 등) 로그온 바로 가기로 켜고 기다림 → 안 되면 까닭 한 줄, 됐으면 ""."""
    data = config.data_dir()
    print("Collo 를 켜는 중…", flush=True)
    (data / setup.START_ERR).unlink(missing_ok=True)
    if not update.start_brain():
        return "Collo 가 꺼져 있어요 → PowerShell 에서 %s 뒤에 다시 열어 주세요" % config.cmd("setup")
    end = time.time() + OPEN_WAIT_S
    while time.time() < end:
        why = setup.start_error(data)
        if why:
            return "Collo 가 안 켜졌어요: " + why
        if brain_at(port) and (data / "web.key").exists():
            return ""
        time.sleep(0.3)
    return "Collo 가 아직 안 켜졌어요 · 1 분 뒤 다시 열어 보고, 그래도 안 되면 %s" % config.cmd("doctor")


def start_why(cfg, e):
    """뇌 켜기 실패 → 사람이 읽을 까닭 한 줄."""
    for name, host in (("web_port", "127.0.0.1"), ("gate_port", gate.bind_host(cfg.get("gate_host")))):
        port = int(cfg.get(name))
        if not setup.port_free(host, port):
            return ("포트 %d 를 다른 프로그램이 쓰거나 윈도우가 막고 있어요 · PC 를 다시 켜 보고, 그래도 안 되면 %s 의 %s 번호를 바꿔 주세요"
                    % (port, config.data_dir() / "config.json", name))
    return "%s (포트 · 자세한 기록 = %s)" % (str(e)[:150] or type(e).__name__, config.data_dir() / "brain.log")


def cmd_pair(cfg, argv):
    if len(argv) < 2:
        print("%s 이름 [--usb]" % config.cmd("pair"))
        return 2
    name, gdir, port = argv[1], config.gate_dir(), int(cfg.get("gate_port"))
    gate.ensure_keys(gdir)
    ip = gate_host(cfg)
    try:
        token = pair.add(gdir, name, wait_s=None if "--usb" in argv else pair.QR_WAIT_S)
    except ValueError as e:
        print("%s (끊으려면 %s 이름)" % (e, config.cmd("unpair")))
        return 1
    if "--usb" in argv:
        p = pair.nvs_csv(gdir, token, ip, port)
        print("굽기 파일: %s (토큰이 들어 있어요. 남에게 보내지 마세요)" % p)
        print("굽기: flash.ps1 -Nvs 를 HERMES_GATE_DIR=%s 로. 굽고 나면 %s" % (gdir, config.cmd("usb-done")))
        return 0
    ssid = pair.current_ssid() or input("와이파이 이름 (기기가 이미 알면 Enter): ").strip()
    pw = getpass.getpass("와이파이 '%s' 비밀번호 (기기가 이미 알면 Enter): " % ssid) if ssid else ""
    show_qr(pair.qr_text(mdns.host_name(), ip, port, token, gate.fingerprint(gdir), ssid, pw))
    print("짝 키를 만들었어요: %s (10 분 안에 기기가 연결 안 되면 키가 저절로 무효가 돼요 · 그때는 다시)" % name)
    return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    cmd = argv[0] if argv else "doctor"
    cfg = config.Config()
    if cmd != "run":
        logging.basicConfig(level=logging.WARNING, format="  !!  %(message)s")   # 경고 (예: gate.json 옮김) 는 화면에
    if cmd in ("doctor", "setup"):
        agents = build_agents(cfg)
        extra = []                                      # 펌웨어 받기 = 실패해도 setup 은 끝까지 (뒤 hermes update 가 다시 받음)
        if cmd == "setup":
            gate.ensure_keys(config.gate_dir())
            lines = setup.setup(cfg, agents, config.gate_dir(), config.data_dir())
            if update.REPO:
                extra = update.fw_fetch()
        else:
            lines = setup.doctor(cfg, agents, hello="--hello" in argv, gdir=config.gate_dir(),
                                 data=config.data_dir(), ws=winsetup,
                                 lan=(gate_host(cfg), int(cfg.get("gate_port"))))
        for ok, text in lines + extra:
            print(("  OK  " if ok else "  !!  ") + text)
        return 0 if all(ok for ok, _ in lines) else 1
    if cmd in ("update", "fw-fetch"):
        lines = update.run() if cmd == "update" else update.fw_fetch()
        for ok, text in lines:
            print(("  OK  " if ok else "  !!  ") + text)
        return 0 if all(ok for ok, _ in lines) else 1
    if cmd == "open":
        port = int(cfg.get("web_port"))
        up = brain_at(port)
        if up is False:                                               # 열쇠 든 주소를 남의 프로그램에 안 보냄
            print("포트 %d 를 다른 프로그램이 쓰고 있어 웹앱을 못 열었어요 · PC 를 다시 켜면 대개 풀려요" % port)
            return 1
        why = "" if up else wake(port)
        if why:
            print(why)
            return 1
        try:
            k = (config.data_dir() / "web.key").read_text(encoding="utf-8").strip()
        except OSError:
            print("웹 키가 없어요 · PC 를 다시 켜 주세요")
            return 1
        url = "http://127.0.0.1:%d/open?k=%s" % (port, k)
        if "--url" in argv[1:]:                                       # 폰 (SSH 포트 전달) 용: 본인이 달라고 할 때만 찍음
            print("이 주소를 폰 브라우저에 붙여 넣으세요 (남에게 보이지 않게 · Collo 를 다시 켜도 그대로, 웹앱 「웹앱 열쇠」 에서 새로 만들 때만 바뀜):")
            print(url)
            return 0
        webbrowser.open(url)                                          # 키 든 주소는 화면 · 로그에 안 찍음
        print("웹앱: http://127.0.0.1:%d/" % port)
        return 0
    if cmd == "phone":
        lines = phone.off(cfg) if argv[1:2] == ["off"] else phone.on(cfg)[0]
        for ok, text in lines:
            print(("  OK  " if ok else "  !!  ") + text)
        if all(ok for ok, _ in lines) and argv[1:2] != ["off"]:
            print("폰에 테일스케일을 켜고, 웹앱의 「폰에서 열기」 QR 을 폰 카메라로 찍으세요.\n  웹앱 열기 = %s\n  끄기 = %s" % (config.cmd("open"), config.cmd("phone off")))
        return 0 if all(ok for ok, _ in lines) else 1
    if cmd == "pair":
        return cmd_pair(cfg, argv)
    if cmd == "unpair" and len(argv) > 1:
        ok = pair.remove(config.gate_dir(), argv[1])
        print(("끊었어요: %s" if ok else "그런 기기 없어요: %s") % argv[1])
        return 0 if ok else 1
    if cmd == "devices":
        ds = pair.devices(config.gate_dir())
        for d in ds:
            print("  %s  (%s)" % (d["name"], time.strftime("%Y-%m-%d %H:%M", time.localtime(d.get("added") or 0))))
        if not ds:
            print("짝 맞춘 기기 없음 → %s 이름" % config.cmd("pair"))
        return 0
    if cmd == "gemini" and len(argv) > 1 and argv[1] in ("on", "off"):
        if argv[1] == "off":
            consent.gemini_off(cfg)
            print("제미나이: 꺼짐")
            return 0
        return 0 if consent.gemini_on(cfg) else 1
    if cmd == "gate-init":
        port = int(cfg.get("gate_port"))
        url_host = gate_host(cfg)
        if url_host.startswith("127."):
            url_host = gate.lan_ip()
        gate.init(config.gate_dir(), url_host, port)
        print("「기기」 토큰을 새로 만들었어요 (전에 구운 「기기」는 다시 구워야 함): %s" % config.gate_dir())
        print("기기 굽기용 파일: %s (토큰이 들어 있어요. 남에게 보내지 마세요)" % (config.gate_dir() / "device_nvs.csv"))
        print("굽고 나면 %s" % config.cmd("usb-done"))
        return 0
    if cmd == "usb-done":
        print("굽기 파일을 지웠어요" if pair.nvs_cleanup(config.gate_dir()) else "지울 굽기 파일이 없어요")
        return 0
    if cmd == "run":
        logging.basicConfig(filename=str(config.data_dir() / "brain.log"), level=logging.INFO,
                            format="%(asctime)s %(name)s %(levelname)s %(message)s", encoding="utf-8")
        winjob.kill_children_on_exit()                  # 뇌가 꺼지면 claude · agy 와 그 자식도 같이 꺼짐
        err = config.data_dir() / setup.START_ERR
        try:
            brain, srv = start(cfg)
        except OSError as e:                            # 로그온 자동 켜기는 창이 없음 → 까닭을 파일로 (open · doctor 가 보여 줌, 1.6.12)
            log.exception("뇌 켜기 실패")
            if brain_at(int(cfg.get("web_port"))):
                print("Collo 가 이미 켜져 있어요")
                return 1
            why = start_why(cfg, e)
            config.write_atomic(err, why)
            print(why)
            return 1
        err.unlink(missing_ok=True)
        update.write_pid()                              # hermes update 가 이 뇌를 끌 때 (번호 + 만든 시각으로 확인)
        print("Collo 켜짐: https://%s:%s (끄기 = Ctrl+C)" % srv.server_address[:2])
        try:
            while True:
                time.sleep(0.5)                         # 윈도우: 시간 없는 wait 는 Ctrl+C 를 못 받음
        except KeyboardInterrupt:
            stop(srv)
        return 0
    if cmd == "echo" and len(argv) > 1 and argv[1] in ("on", "off"):
        cfg.set_agent("echo", on=argv[1] == "on")
        print("따라 말하기: %s" % argv[1])
        return 0
    print(__doc__)
    return 2
