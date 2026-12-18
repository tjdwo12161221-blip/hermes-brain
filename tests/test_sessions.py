import threading
import time

from hermes import permit
from hermes.agents import claude_code as cc
from hermes.agents.base import Agent
from hermes.agents.echo import EchoAgent
from hermes.config import Config
from hermes.permit import Permits
from hermes.sessions import Brain
from tests.helpers import wait_until


class Fake(Agent):
    def __init__(self, key, st=("ready", ""), rows=()):
        self.key, self.label, self._st, self._rows = key, key.upper(), st, list(rows)
        self.told = []
        self.status_calls = 0

    def status(self):
        self.status_calls += 1
        return self._st

    def sessions(self):
        return [dict(r) for r in self._rows]

    def detail(self, sid, n=1):
        return {"id": sid, "feed": [{"me": "m", "me_imgs": [], "items": []}], "more": False} if sid == "1" else None

    def tell(self, sid, text, files=()):
        self.told.append((sid, text))
        return (sid or "new1"), None

    def stop(self, sid):
        return None if sid == "1" else "일하는 중이 아니에요"


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def cfg(tmp_path, **agents):
    c = Config(tmp_path / "config.json")
    for k, on in agents.items():
        c.set_agent(k, on=on)
    return c


def sync(f):
    f()


def brain(agents, c, **kw):
    """상태 확인을 그 자리에서 (시험용 spawn)."""
    return Brain(agents, c, spawn=sync, **kw)


def row(i, state="done", age=0):
    return {"id": i, "title": "t" + i, "state": state, "note": "", "text": "", "ask": "", "age": age, "since": None}


def test_rows_prefixed_and_sorted(tmp_path):
    a = Fake("aa", rows=[row("1", "done", 5), row("2", "working", 9)])
    b = Fake("bb", rows=[row("3", "question", 50), row("4", "stalled", 1)])
    br = brain([a, b], cfg(tmp_path, aa=True, bb=True))
    st = br.state()
    assert [r["id"] for r in st["sessions"]] == ["bb:3", "bb:4", "aa:2", "aa:1"]
    assert st["sessions"][0]["agent"] == "bb"
    assert isinstance(st["v"], str) and isinstance(st["now"], float)


def test_off_agent_hidden(tmp_path):
    a = Fake("aa", rows=[row("1")])
    br = brain([a], cfg(tmp_path, aa=False))
    assert br.state()["sessions"] == []
    assert br.tell("aa:1", "x") == ("error", "없는 세션이에요")


def test_status_rows(tmp_path):
    miss = Fake("m1", st=("missing", "설치 안 됨"), rows=[row("1")])
    off = Fake("m2", st=("off", "동의 필요"), rows=[row("1")])
    out = Fake("m3", st=("logged_out", "PC 에서 다시 로그인"), rows=[row("1")])
    lim = Fake("m4", st=("limit", "한도 · 오후 3시에 풀림"), rows=[row("1")])
    br = brain([miss, off, out, lim], cfg(tmp_path, m1=True, m2=True, m3=True, m4=True))
    rows = br.state()["sessions"]
    # 동의 전 (off) 만 통째로 숨김. 로그인 풀림 · 한도 = 상태 줄 + 세션들, 설치 안 됨 = 세션들만
    assert [r["id"] for r in rows] == ["m3:_", "m4:_", "m1:1", "m3:1", "m4:1"]
    assert rows[0]["state"] == "stalled" and rows[0]["note"] == "PC 에서 다시 로그인"
    assert rows[0]["title"] == "M3"
    assert br.tell("m3:_", "x")[0] == "error"
    assert br.session("m3:_", 1) is None


def test_status_cached_60s(tmp_path):
    clk = Clock()
    a = Fake("aa", rows=[row("1")])
    br = brain([a], cfg(tmp_path, aa=True), clock=clk)
    br.state(); br.state()
    assert a.status_calls == 1
    clk.t += 61
    br.state()
    assert a.status_calls == 2


def test_broken_agent_does_not_break_list(tmp_path):
    class Broken(Fake):
        def sessions(self):
            raise RuntimeError("고장")

    br = brain([Broken("x"), Fake("aa", rows=[row("1")])], cfg(tmp_path, x=True, aa=True))
    assert [r["id"] for r in br.state()["sessions"]] == ["aa:1"]


def test_bad_ids_dropped(tmp_path):
    a = Fake("aa", rows=[row("ok"), row("나쁜 id"), row("x" * 200)])
    br = brain([a], cfg(tmp_path, aa=True))
    assert [r["id"] for r in br.state()["sessions"]] == ["aa:ok"]


def test_session_detail_and_unknown(tmp_path):
    br = brain([Fake("aa", rows=[row("1")])], cfg(tmp_path, aa=True))
    d = br.session("aa:1", 2)
    assert d["id"] == "aa:1" and d["feed"][0]["me"] == "m"
    assert br.session("aa:9", 1) is None
    assert br.session("zz:1", 1) is None
    assert br.session("nocolon", 1) is None


def test_tell_sent_or_queued(tmp_path):
    a = Fake("aa", rows=[row("1", "done"), row("2", "working")])
    br = brain([a], cfg(tmp_path, aa=True))
    assert br.tell("aa:1", "하나") == ("sent", None)
    assert br.tell("aa:2", "둘") == ("queued", None)
    assert a.told == [("1", "하나"), ("2", "둘")]


def test_new_uses_new_agent_then_fallback(tmp_path):
    clk = Clock()
    c = cfg(tmp_path, aa=True, bb=True)
    c.set("new_agent", "aa")
    a = Fake("aa", st=("logged_out", "x"))
    b = Fake("bb")
    br = brain([a, b], c, clock=clk)
    assert br.new("일 시작") is None
    assert b.told == [(None, "일 시작")] and a.told == []
    assert br.new("또") == "새 세션은 10 초에 하나만 열어요"
    clk.t += 11
    assert br.new("  ") == "빈 말이에요"


def test_new_with_picked_agent(tmp_path):
    """옆 칸에서 고른 계정 = 그 계정으로만. 못 쓰는 계정이면 다른 계정으로 몰래 열지 않고 오류."""
    clk = Clock()
    c = cfg(tmp_path, aa=True, bb=True, cc=True)
    a, b, x = Fake("aa"), Fake("bb"), Fake("cc", st=("logged_out", "x"))
    br = brain([a, b, x], c, clock=clk)
    assert br.new("회사 일", "bb") is None
    assert b.told == [(None, "회사 일")] and a.told == []
    clk.t += 11
    assert br.new("안 됨", "cc") == "고른 AI 를 지금 못 써요"
    clk.t += 11
    assert br.new("없음", "zz") == "고른 AI 를 지금 못 써요"
    assert a.told == [] and x.told == []


def test_new_nothing_ready(tmp_path):
    br = brain([Fake("aa", st=("missing", ""))], cfg(tmp_path, aa=True))
    assert "쓸 수 있는 AI 가 없어요" in br.new("x")


def test_stop(tmp_path):
    br = brain([Fake("aa", rows=[row("1")])], cfg(tmp_path, aa=True))
    assert br.stop("aa:1") is None
    assert br.stop("aa:2") == "일하는 중이 아니에요"
    assert br.stop("zz:1") == "없는 세션이에요"


def test_answer_always_409_in_stage1(tmp_path):
    br = brain([], cfg(tmp_path))
    assert br.answer({"id": "r1", "text": "a"}) == (409, {"ok": False, "error": "이미 끝난 물음이에요"})


def test_settings_roundtrip_and_validation(tmp_path):
    c = cfg(tmp_path)
    br = brain([], c)
    assert br.settings() == {}
    assert br.set_settings({"pins": ["echo:1"], "hapWheel": True, "theme": "light", "rep": 130}) is None
    assert br.settings() == {"pins": ["echo:1"], "hapWheel": True, "theme": "light", "rep": 130}
    assert br.set_settings({"theme": "x" * 41}) is not None
    assert br.set_settings({"obj": {"a": 1}}) is not None
    assert br.set_settings([1]) is not None
    assert Config(c.path).get("device")["theme"] == "light"


def test_settings_limits(tmp_path):
    # 기기가 아무 키나 계속 보내도 config.json 이 끝없이 커지지 않게
    c = cfg(tmp_path)
    br = brain([], c)
    real = {"zoom": 1.15, "theme": "light", "repeatMs": 130, "alerts": "all", "sound": True, "haptic": 2,
            "hapWheel": True, "hidePersonal": False, "dimMin": 10,
            "pins": ["claude:" + "a" * 83] * 5}                   # 지금 기기 · 가짜 Hermes 가 쓰는 키 전부
    assert br.set_settings(real) is None
    assert br.set_settings({"k%d" % i: i for i in range(64 - len(real))}) is None
    assert len(Config(c.path).get("device")) == 64
    assert br.set_settings({"more": 1}) == "설정이 너무 많아요"   # 새 키 = 상한 넘음
    assert br.set_settings({"zoom": 1, "k0": 5}) is None         # 있던 키 고치기는 됨
    assert br.set_settings({"k%d" % i: 0 for i in range(65)}) is not None
    assert br.set_settings({"x" * 41: 1}) is not None            # 키 길이
    big = ["가" * 200] * 4                                        # 값 하나 2 KB 넘음 (UTF-8 바이트로)
    assert br.set_settings({"k1": big}) == "설정 값이 너무 커요: k1"
    d = Config(c.path).get("device")
    assert len(d) == 64 and d["k0"] == 5 and d["k1"] == 1 and "more" not in d


def test_with_real_echo(tmp_path):
    br = Brain([EchoAgent(tmp_path / "e.json")], cfg(tmp_path, echo=True))
    assert br.new("안녕") is None
    wait_until(lambda: br.state()["sessions"] and br.state()["sessions"][0]["state"] == "done")
    r = br.state()["sessions"][0]
    assert r["id"].startswith("echo:") and r["text"] == "따라 말하기: 안녕"
    assert br.tell(r["id"], "또") == ("sent", None)
    wait_until(lambda: len(br.session(r["id"], 5)["feed"]) == 2)


def test_failed_status_keeps_sessions(tmp_path):
    # 상태 확인이 한 번 실패해도 (작업 중 포함) 세션이 사라지지 않음 → 기기가 캐시를 안 버림
    class Bad(Fake):
        def status(self):
            raise RuntimeError("agy 가 안 답함")

    br = brain([Bad("aa", rows=[row("1", "working"), row("2")])], cfg(tmp_path, aa=True))
    assert [r["id"] for r in br.state()["sessions"]] == ["aa:1", "aa:2"]


def test_status_never_blocks_state(tmp_path):
    # agy login --status 가 20 초 걸려도 /api/state 는 바로 (기기는 6 초면 포기)
    go = threading.Event()

    class Slow(Fake):
        def status(self):
            self.status_calls += 1
            go.wait(10)
            return ("logged_out", "PC 터미널에서 agy login")

    a = Slow("aa", rows=[row("1")])
    br = Brain([a], cfg(tmp_path, aa=True))             # 기본 spawn = 뒤 스레드
    try:
        t0 = time.monotonic()
        for _ in range(3):
            assert [r["id"] for r in br.state()["sessions"]] == ["aa:1"]   # 첫 확인 전 = 준비됨으로 봄
        assert br.tell("aa:1", "x") == ("sent", None)
        assert time.monotonic() - t0 < 1
        assert a.status_calls == 1                       # 확인은 AI 마다 하나씩만 돎
    finally:
        go.set()
    wait_until(lambda: [r["id"] for r in br.state()["sessions"]] == ["aa:_", "aa:1"])
    assert br.tell("aa:1", "y") == ("error", "PC 터미널에서 agy login")


def test_status_spawn_failure_retries(tmp_path):
    n = []

    def bad_spawn(f):
        n.append(1)
        if len(n) == 1:
            raise RuntimeError("스레드 못 띄움")
        f()

    a = Fake("aa", st=("logged_out", "x"), rows=[row("1")])
    br = Brain([a], cfg(tmp_path, aa=True), spawn=bad_spawn)
    assert [r["id"] for r in br.state()["sessions"]] == ["aa:1"]
    assert [r["id"] for r in br.state()["sessions"]] == ["aa:_", "aa:1"]


# ── 2 차 허락 문

def ask_bg(p, sid, tool, inp):
    got = {}
    th = threading.Thread(target=lambda: got.__setitem__("r", p.ask(sid, tool, inp)), daemon=True)
    th.start()
    return th, got


def test_question_row_and_req(tmp_path):
    p = Permits()
    a = Fake("aa", rows=[row("1", "working", 3), row("2", "done", 1)])
    br = brain([a], cfg(tmp_path, aa=True), permits=p)
    v0 = br.state()["v"]
    th, _ = ask_bg(p, "aa:1", "Bash", {"command": "npm test", "description": "시험"})
    wait_until(lambda: p.pending("aa:1"))
    st = br.state()
    r = st["sessions"][0]
    assert r["id"] == "aa:1" and r["state"] == "question"            # question 이 맨 앞
    assert r["req"] == {"id": p.pending("aa:1")["id"], "kind": "perm", "tool": "Bash", "desc": "npm test",
                        "why": "시험", "always": "", "pc": False}                  # Bash = 「항상」 단추 없음
    assert "req" not in st["sessions"][1]
    assert st["v"] != v0
    p.answer("aa:1", "deny")
    th.join(5)
    assert br.state()["sessions"][0]["state"] == "working"


def test_answer_allow_releases(tmp_path):
    p = Permits()
    br = brain([Fake("aa", rows=[row("1", "working")])], cfg(tmp_path, aa=True), permits=p)
    th, got = ask_bg(p, "aa:1", "Write", {"file_path": "hello.txt", "content": "hi"})
    wait_until(lambda: p.pending("aa:1"))
    qid = br.state()["sessions"][0]["req"]["id"]
    assert br.answer({"id": qid, "behavior": "allow", "always": True}) == (200, {"ok": True, "error": None})
    th.join(5)
    assert got["r"] == {"behavior": "allow", "updatedInput": {"file_path": "hello.txt", "content": "hi"}}
    assert p.ask("aa:1", "Write", {"file_path": "b"})["behavior"] == "allow"       # 항상 허용 = 다시 안 물음


def test_answer_no_question_409(tmp_path):
    p = Permits()
    br = brain([Fake("aa", rows=[row("1", "working")])], cfg(tmp_path, aa=True), permits=p)
    gone = (409, {"ok": False, "error": "이미 끝난 물음이에요"})
    assert br.answer({"id": "aa:1:1", "behavior": "allow"}) == gone
    assert br.answer({"behavior": "allow"}) == gone
    th, _ = ask_bg(p, "aa:1", "Bash", {"command": "ls"})
    qid = wait_until(lambda: p.pending("aa:1"))["id"]
    assert br.answer({"id": qid + "0", "behavior": "allow"}) == gone            # 그새 바뀐 물음 · 옛 물음 id
    assert br.answer({"id": "aa:1", "behavior": "allow"}) == gone               # 세션 id 가 아니라 물음 id 로
    assert p.pending("aa:1") is not None
    p.answer("aa:1", "deny")
    th.join(5)


def test_answer_bad_behavior_400(tmp_path):
    p = Permits()
    br = brain([Fake("aa", rows=[row("1", "working")])], cfg(tmp_path, aa=True), permits=p)
    th, _ = ask_bg(p, "aa:1", "Bash", {"command": "ls"})
    qid = wait_until(lambda: p.pending("aa:1"))["id"]
    assert br.answer({"id": qid, "behavior": "maybe"}) == (400, {"ok": False, "error": "behavior 는 allow · deny"})
    assert br.answer({"id": qid, "text": "   "})[0] == 400        # 빈 말
    assert p.pending("aa:1") is not None
    assert br.answer({"id": qid, "text": "글 답"})[0] == 200        # 말로 답 (1.4: 펌웨어 · tower 모양) → 거절 + 그 말
    th.join(5)


def test_answer_pc_409(tmp_path):
    p = Permits()
    br = brain([Fake("aa", rows=[row("1", "working")])], cfg(tmp_path, aa=True), permits=p)
    th, _ = ask_bg(p, "aa:1", "Bash", {"command": "ls"})
    qid = wait_until(lambda: p.pending("aa:1"))["id"]
    assert br.answer({"id": qid, "pc": True}) == (409, {"ok": False, "error": "이 세션은 기기에서 답해요"})
    assert p.pending("aa:1") is not None
    p.answer("aa:1", "deny")
    th.join(5)


def test_stop_closes_open_question(tmp_path):
    # 멈춘 세션의 물음은 바로 거절 → 다음 차례 물음이 5 분 막히지 않음
    p = Permits()
    br = brain([Fake("aa", rows=[row("1", "working")])], cfg(tmp_path, aa=True), permits=p)
    th, got = ask_bg(p, "aa:1", "Bash", {"command": "ls"})
    wait_until(lambda: p.pending("aa:1"))
    assert br.stop("aa:1") is None
    th.join(5)
    assert got["r"]["behavior"] == "deny" and p.pending("aa:1") is None


def test_stop_closes_question_even_if_not_working(tmp_path):
    # runner 가 「일하는 중 아님」 이어도 (클로드가 이미 꺼짐) 남은 물음은 닫음
    p = Permits()
    br = brain([Fake("aa", rows=[row("2", "done")])], cfg(tmp_path, aa=True), permits=p)
    th, got = ask_bg(p, "aa:2", "Edit", {"file_path": "a"})
    wait_until(lambda: p.pending("aa:2"))
    assert br.stop("aa:2") == "일하는 중이 아니에요"
    th.join(5)
    assert got["r"]["behavior"] == "deny" and p.pending("aa:2") is None


def test_brain_wires_turn_end(tmp_path):
    # 뇌가 만들 때 on_turn_end 를 permits.cancel("<key>:<id>") 로 이어 줌 (이미 있으면 그대로)
    class Turn(Fake):
        def __init__(self, key, cb=None):
            super().__init__(key, rows=[row("1", "working")])
            self.on_turn_end = cb

    p = Permits()
    mine = lambda sid: None
    a, b, c = Turn("aa"), Turn("bb", cb=mine), Fake("cc")
    brain([a, b, c], cfg(tmp_path, aa=True, bb=True, cc=True), permits=p)
    assert b.on_turn_end is mine and not hasattr(c, "on_turn_end")
    th, got = ask_bg(p, "aa:1", "Edit", {"file_path": "a"})
    wait_until(lambda: p.pending("aa:1"))
    a.on_turn_end("1")
    th.join(5)
    assert got["r"] == {"behavior": "deny", "message": permit.ENDED}
    d = Turn("dd")
    brain([d], cfg(tmp_path, dd=True))                    # 허락 문 없음 = 안 이음
    assert d.on_turn_end is None


def test_claude_turn_end_closes_questions(tmp_path):
    # 클로드가 비정상으로 끝나면 떠 있는 물음 · 줄 선 물음이 5 분 남지 않고 바로 거절
    go = threading.Event()

    def run(args, cwd, env, timeout, cancel):
        go.wait(10)
        return 1, "", "claude 죽음"

    a = cc.ClaudeCodeAgent(tmp_path / "s.json", tmp_path / "work", which=lambda n: r"C:\x\claude.exe", run=run,
                           claude_dir=tmp_path / "ch", permit=lambda sid: "p.json")
    p = Permits()
    br = brain([a], cfg(tmp_path, claude=True), permits=p)
    sid, _ = a.tell(None, "일 해")
    full = "claude:" + sid
    th1, got1 = ask_bg(p, full, "Edit", {"file_path": "a"})
    assert wait_until(lambda: br.state()["sessions"][0]["state"] == "question")
    th2, got2 = ask_bg(p, full, "Write", {"file_path": "b"})
    time.sleep(0.3)                                       # 둘째가 줄에 설 때까지
    go.set()
    th1.join(5)
    th2.join(5)
    ended = {"behavior": "deny", "message": permit.ENDED}
    assert got1["r"] == ended and got2["r"] == ended
    assert p.pending(full) is None


def test_answer_from_before_restart_409(tmp_path):
    # 뇌를 다시 켜면 물음 번호가 1 부터지만 앞글자가 달라 옛 답이 안 맞음
    old = Permits()
    th, _ = ask_bg(old, "aa:1", "Edit", {"file_path": "a"})
    old_q = wait_until(lambda: old.pending("aa:1"))["id"]
    old.answer("aa:1", "deny")
    th.join(5)
    p = Permits()
    br = brain([Fake("aa", rows=[row("1", "working")])], cfg(tmp_path, aa=True), permits=p)
    th, got = ask_bg(p, "aa:1", "Edit", {"file_path": "a"})
    new_q = wait_until(lambda: p.pending("aa:1"))["id"]
    assert new_q != old_q and new_q.endswith("-1") and old_q.endswith("-1")
    assert br.answer({"id": old_q, "behavior": "allow"}) == (409, {"ok": False, "error": "이미 끝난 물음이에요"})
    assert br.answer({"id": new_q, "behavior": "deny"})[0] == 200
    th.join(5)
    assert got["r"]["behavior"] == "deny"


def test_state_shows_allow_all_and_changes_v(tmp_path):
    from hermes.permit import Permits
    box = {"on": False}
    br = Brain([EchoAgent(tmp_path / "e.json")], cfg(tmp_path, echo=True), permits=Permits(auto=lambda: box["on"]))
    a = br.state()
    box["on"] = True
    b = br.state()
    assert a["allow_all"] is False and b["allow_all"] is True and a["v"] != b["v"]


# ── 1.2: 클로드 계정 여럿 · 이름 바꾸기 · 제목 자르기 ──
from hermes.titles import Titles  # noqa: E402


class Acct(Fake):
    """클로드 계정 어댑터 흉내 (kind = "claude", key = claude · claude2 …)."""
    kind = "claude"

    def __init__(self, key, name="", **kw):
        super().__init__(key, **kw)
        self.label, self.name = "클로드 코드", name


def test_rows_agent_is_kind_and_acct_is_account_name(tmp_path):
    main = Acct("claude", name="메인", rows=[row("1")])
    work = Acct("claude2", name="회사", rows=[row("2")])
    side = Acct("claude3", rows=[row("3")])                            # 이름 없음 = key
    gem = Fake("gemini", rows=[row("4")])
    br = brain([main, work, side, gem], cfg(tmp_path, claude=True, claude2=True, claude3=True, gemini=True))
    got = {r["id"]: (r["agent"], r["acct"]) for r in br.state()["sessions"]}
    assert got == {"claude:1": ("claude", ""), "claude2:2": ("claude", "회사"), "claude3:3": ("claude", "claude3"),
                   "gemini:4": ("gemini", "")}                          # 기본 계정 = "" (기기는 로고를 agent 로)


def test_status_row_has_kind_and_acct(tmp_path):
    work = Acct("claude2", name="회사", st=("logged_out", "다시 로그인"), rows=[row("1")])
    br = brain([work], cfg(tmp_path, claude2=True))
    r = br.state()["sessions"][0]
    assert (r["id"], r["agent"], r["acct"], r["title"], r["state"]) == ("claude2:_", "claude", "회사", "클로드 코드", "stalled")


def test_routing_for_every_account_key(tmp_path):
    work = Acct("claude2", rows=[row("1", "done")])
    br = brain([Acct("claude"), work], cfg(tmp_path, claude=True, claude2=True))
    assert br.tell("claude2:1", "회사 일") == ("sent", None)
    assert work.told == [("1", "회사 일")]
    assert br.session("claude2:1", 1)["id"] == "claude2:1"
    assert br.stop("claude2:1") is None
    c = cfg(tmp_path, claude=True, claude2=True)
    c.set("new_agent", "claude2")
    br = brain([Acct("claude"), work], c)
    assert br.new("새 일") is None and work.told[-1] == (None, "새 일")


def test_device_title_cut_16_with_mark(tmp_path):
    long16 = "가" * 16
    a = Fake("aa", rows=[dict(row("1"), title=long16), dict(row("2"), title="나" * 17), dict(row("3"), title="abc")])
    br = brain([a], cfg(tmp_path, aa=True))
    got = {r["id"]: r["title"] for r in br.state()["sessions"]}
    assert got == {"aa:1": long16, "aa:2": "나" * 15 + "…", "aa:3": "abc"}
    assert all(len(t) <= 16 for t in got.values())


def test_rename_shows_on_device_and_changes_v(tmp_path):
    t = Titles(tmp_path / "titles.json")
    a = Fake("aa", rows=[row("1"), row("2")])
    br = brain([a], cfg(tmp_path, aa=True), titles=t)
    v0 = br.state()["v"]
    t.set("aa:1", "설계 검토")
    st = br.state()
    assert {r["id"]: r["title"] for r in st["sessions"]} == {"aa:1": "설계 검토", "aa:2": "t2"}
    assert st["v"] != v0                                              # 기기가 바뀐 이름을 다시 그리게
    t.set("aa:1", "아주 긴 이름을 붙여 본 세션 이름입니다")
    assert br.state()["sessions"][0]["title"] == "아주 긴 이름을 붙여 본 세…"
    t.set("aa:1", "")
    assert {r["id"]: r["title"] for r in br.state()["sessions"]}["aa:1"] == "t1"


def test_add_and_drop_agent_while_running(tmp_path):
    p = Permits()
    c = cfg(tmp_path, claude=True, claude2=True)
    br = brain([Acct("claude", rows=[row("1")])], c, permits=p)
    work = Acct("claude2", name="회사", rows=[row("9", "working")])
    work.on_turn_end = None
    br.add_agent(work)
    assert [r["id"] for r in br.state()["sessions"]] == ["claude2:9", "claude:1"]
    assert br.tell("claude2:9", "x") == ("queued", None)
    th, got = ask_bg(p, "claude2:9", "Edit", {"file_path": "a"})
    wait_until(lambda: p.pending("claude2:9"))
    work.on_turn_end("9")                                             # 더한 어댑터도 허락 물음 닫기가 이어짐
    th.join(5)
    assert got["r"]["behavior"] == "deny"
    br.drop_agent("claude2")
    assert [r["id"] for r in br.state()["sessions"]] == ["claude:1"]
    assert br.tell("claude2:9", "x") == ("error", "없는 세션이에요")
    br.drop_agent("claude2")                                          # 없는 것 = 그대로


def test_titles_store(tmp_path):
    p = tmp_path / "d" / "titles.json"
    t = Titles(p)
    assert t.get("claude:1") == ""
    t.set("claude:1", "  첫  이름 ")
    t.set("claude2:2", "둘")
    assert Titles(p).get("claude:1") == "첫 이름" and Titles(p).all() == {"claude:1": "첫 이름", "claude2:2": "둘"}
    t.set("claude:1", "")
    assert "claude:1" not in Titles(p).all()
    assert not p.with_name("titles.json.tmp").exists()
    p.write_text("{깨짐", encoding="utf-8")
    assert Titles(p).all() == {}
    p.write_text('{"a:1": 3, "a:2": "ok", "a:3": ""}', encoding="utf-8")
    assert Titles(p).all() == {"a:2": "ok"}


def test_titles_store_bounded(tmp_path):
    from hermes import titles
    t = Titles(tmp_path / "titles.json")
    for i in range(titles.MAX + 5):
        t.set("aa:%d" % i, "n%d" % i)
    got = Titles(tmp_path / "titles.json").all()
    assert len(got) == titles.MAX and "aa:0" not in got and got["aa:%d" % (titles.MAX + 4)] == "n%d" % (titles.MAX + 4)


def test_state_row_keys_match_fixture(tmp_path):
    # 가상 기기 · 펌웨어 약속 (tests/fixtures/web_fake.json 의 GET /api/state 줄 모양)
    import json
    from pathlib import Path
    fx = json.loads((Path(__file__).parent / "fixtures" / "web_fake.json").read_text(encoding="utf-8"))["GET /api/state"]
    work = cc.ClaudeCodeAgent(tmp_path / "s.json", tmp_path / "work", which=lambda n: r"C:\x\claude.exe",
                              run=lambda *a: (0, cc.json.dumps({"type": "result", "result": "됨", "session_id": "x"}), ""),
                              claude_dir=tmp_path / ".claude-work", key="claude2", name="회사")
    br = brain([work], cfg(tmp_path, claude2=True))
    sid, _ = work.tell(None, "도면 검토해 줘")
    wait_until(lambda: br.state()["sessions"][0]["state"] == "done")
    st = br.state()
    assert set(st) == set(fx)
    r = st["sessions"][0]
    assert set(r) == set(fx["sessions"][0])
    assert (r["id"], r["agent"], r["acct"]) == ("claude2:" + sid, "claude", "회사")
