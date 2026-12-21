import logging
import re
import threading
import time

from hermes import gate, permit
from hermes.permit import Permits
from tests.helpers import wait_until

SID = "claude:11111111-2222-3333-4444-555555555555"


def ask_bg(p, sid, tool, inp):
    """다른 스레드에서 ask → 결과는 got["r"]."""
    got = {}
    th = threading.Thread(target=lambda: got.__setitem__("r", p.ask(sid, tool, inp)), daemon=True)
    th.start()
    return th, got


def ask_bg_cut(p, sid, tool, inp):
    got = {}
    th = threading.Thread(target=lambda: got.__setitem__("r", p.ask(sid, tool, inp, cut=True)), daemon=True)
    th.start()
    return th, got


def test_allow_returns_original_input():
    p = Permits()
    inp = {"command": "ls -la", "description": "목록 보기"}
    th, got = ask_bg(p, SID, "Bash", inp)
    wait_until(lambda: p.pending(SID))
    assert p.answer(SID, "allow") is None
    th.join(5)
    assert got["r"] == {"behavior": "allow", "updatedInput": inp}
    assert p.pending(SID) is None


def test_deny_message():
    p = Permits()
    th, got = ask_bg(p, SID, "Bash", {"command": "rm -rf x"})
    wait_until(lambda: p.pending(SID))
    assert p.answer(SID, "deny") is None
    th.join(5)
    assert got["r"] == {"behavior": "deny", "message": "기기에서 거절했어요"}


def test_timeout_denies():
    p = Permits(wait_s=0.2)
    assert p.ask(SID, "Bash", {"command": "ls"}) == {"behavior": "deny",
                                                     "message": "기기에서 5 분 안에 답이 없어 거절했어요"}
    assert p.pending(SID) is None


def test_timeout_follows_clock():
    # 시계를 넘기면 실제로 5 분을 안 기다려도 시간 초과
    t = [1000.0]
    p = Permits(clock=lambda: t[0])
    th, got = ask_bg(p, SID, "Bash", {"command": "ls"})
    wait_until(lambda: p.pending(SID))
    t[0] += permit.WAIT_S + 1
    th.join(5)
    assert got["r"]["behavior"] == "deny"


def test_always_allows_same_tool_only():
    p = Permits()
    th, got = ask_bg(p, SID, "Edit", {"file_path": "a.py"})
    wait_until(lambda: p.pending(SID))
    assert p.answer(SID, "allow", always=True) is None
    th.join(5)
    assert got["r"]["behavior"] == "allow"
    assert p.ask(SID, "Edit", {"file_path": "b.py"}) == {"behavior": "allow", "updatedInput": {"file_path": "b.py"}}
    assert p.pending(SID) is None
    th2, got2 = ask_bg(p, SID, "Write", {"file_path": "a.txt", "content": "x"})   # 다른 도구 = 다시 물음
    wait_until(lambda: p.pending(SID))
    assert p.pending(SID)["tool"] == "Write"
    p.answer(SID, "deny")
    th2.join(5)
    assert got2["r"]["behavior"] == "deny"
    th3, got3 = ask_bg(p, "claude:other", "Edit", {"file_path": "a.py"})          # 다른 세션 = 다시 물음
    wait_until(lambda: p.pending("claude:other"))
    p.answer("claude:other", "deny")
    th3.join(5)


def test_no_always_for_shell_tools():
    # Bash · PowerShell 을 한 번 「항상」 하면 그 세션의 모든 명령이 안 묻게 됨 → 단추 없음 · 기억 안 함
    p = Permits()
    for tool in ("Bash", "PowerShell"):
        th, got = ask_bg(p, SID, tool, {"command": "ls"})
        req = wait_until(lambda: p.pending(SID))
        assert req["always"] == ""
        assert p.answer(SID, "allow", always=True) is None
        th.join(5)
        assert got["r"]["behavior"] == "allow"
        th2, got2 = ask_bg(p, SID, tool, {"command": "rm -rf x"})              # 다시 물음
        assert wait_until(lambda: p.pending(SID))["desc"] == "rm -rf x"
        p.answer(SID, "deny")
        th2.join(5)
        assert got2["r"]["behavior"] == "deny"


def test_always_deny_does_not_remember():
    p = Permits()
    th, _ = ask_bg(p, SID, "Bash", {"command": "ls"})
    wait_until(lambda: p.pending(SID))
    p.answer(SID, "deny", always=True)
    th.join(5)
    th2, got2 = ask_bg(p, SID, "Bash", {"command": "ls"})
    wait_until(lambda: p.pending(SID))
    p.answer(SID, "deny")
    th2.join(5)


def test_pending_shape():
    p = Permits()
    th, _ = ask_bg(p, SID, "Bash", {"command": "npm test", "description": "시험 돌리기"})
    req = wait_until(lambda: p.pending(SID))
    assert req["kind"] == "perm" and req["tool"] == "Bash"
    assert req["desc"] == "npm test" and req["why"] == "시험 돌리기"
    assert req["always"] == ""                     # Bash = 「항상」 단추 없음
    assert req["id"].startswith(SID + ":")         # 물음마다 다른 id (기기가 보내는 답의 id)
    p.answer(SID, "deny")
    th.join(5)
    th, _ = ask_bg(p, SID, "Edit", {"file_path": "a.py"})
    req = wait_until(lambda: p.pending(SID))
    assert req["always"] == "Edit"                 # 펌웨어는 글자로 읽음 (「Edit · 다시 안 물어요」)
    p.answer(SID, "deny")
    th.join(5)


def test_desc_fields():
    p = Permits()
    cases = [("Edit", {"file_path": r"C:\a.py", "old_string": "x"}, r"C:\a.py"),
             ("Write", {"content": "x", "file_path": "b.txt"}, "b.txt"),
             ("MultiEdit", {"file_path": "c.txt"}, "c.txt"),
             ("Read", {"file_path": "d.txt"}, "d.txt"),
             ("NotebookEdit", {"notebook_path": "e.ipynb", "new_source": "x"}, "e.ipynb"),
             ("WebFetch", {"prompt": "요약", "url": "https://example.com"}, "https://example.com"),
             ("mcp__x__y", {"n": 3, "q": "첫 글자"}, "첫 글자"),
             ("Bash", {"command": "a" * 150 + "b" * 150}, "a" * 120 + " … " + "b" * 70)]
    for tool, inp, desc in cases:
        assert permit.make_req("q1", tool, inp)["desc"] == desc, tool
    assert len(permit.make_req("q1", "Bash", {"command": "ls", "description": "y" * 300})["why"]) == 120


def test_long_desc_head_tail_and_no_always():
    # 200 자 넘는 표시 = 앞 120 + " … " + 끝 70, 가운데가 숨으니 「항상」 단추 없음 · always 답 무시
    req = permit.make_req("q1", "Edit", {"file_path": "p" * 200})
    assert req["desc"] == "p" * 200 and req["always"] == "Edit"           # 200 자까지는 그대로
    path = "h" * 130 + "m" * 100 + "t" * 80
    req = permit.make_req("q1", "Edit", {"file_path": path})
    assert req["desc"] == "h" * 120 + " … " + "t" * 70 and req["always"] == ""
    p = Permits()
    th, got = ask_bg(p, SID, "Edit", {"file_path": path})
    wait_until(lambda: p.pending(SID))
    assert p.answer(SID, "allow", always=True) is None
    th.join(5)
    assert got["r"] == {"behavior": "allow", "updatedInput": {"file_path": path}}
    th2, _ = ask_bg(p, SID, "Edit", {"file_path": "a.py"})                # 기억 안 함 = 다시 물음
    assert wait_until(lambda: p.pending(SID))["always"] == "Edit"
    p.answer(SID, "deny")
    th2.join(5)


def test_cut_flag_means_no_always():
    # permit_mcp 가 원본을 잘라 보냈으면 (cut) 단추 없음 · always 답 무시
    req = permit.make_req("q1", "Write", {"file_path": "h" * 1000 + "t" * 1000}, cut=True)
    assert req["desc"] == "h" * 120 + " … " + "t" * 70 and req["always"] == ""
    p = Permits()
    th, got = ask_bg_cut(p, SID, "Write", {"file_path": "h" * 1000 + "t" * 1000})
    assert wait_until(lambda: p.pending(SID))["always"] == ""
    p.answer(SID, "allow", always=True)
    th.join(5)
    th2, _ = ask_bg(p, SID, "Write", {"file_path": "a.txt"})
    assert wait_until(lambda: p.pending(SID))["always"] == "Write"
    p.answer(SID, "deny")
    th2.join(5)


def test_slim_keeps_display_fields_only():
    # permit_mcp → local 로 보낼 입력: 표시 칸 · description 만, 각 2000 자까지 (넘으면 앞 · 끝 반씩)
    big = {"file_path": "a.txt", "content": "x" * 300000, "description": "큰 파일"}
    assert permit.slim("Write", big) == ({"file_path": "a.txt", "description": "큰 파일",
                                          "_what": ["새 파일 · 1 줄", "+ " + "x" * 77 + "…"]}, False)
    assert permit.slim("mcp__x__y", {"n": 3, "q": "첫 글자", "r": "둘째"}) == ({"q": "첫 글자"}, False)
    assert permit.slim("Bash", {"timeout": 5}) == ({}, False)
    got, cut = permit.slim("Bash", {"command": "h" * 3000 + "t" * 3000, "description": "d" * 2500})
    assert cut is True
    assert got["command"] == "h" * 1000 + " " + "t" * 999
    assert len(got["description"]) == 2000
    assert permit.slim("Bash", {"command": "ls", "description": "d" * 2500})[1] is False   # 설명만 길면 단추는 그대로


def test_slim_then_req_matches_original():
    # 잘라 보낸 입력으로 만든 표시 = 원본으로 만든 표시 (빈칸이 많아도)
    cases = [("Bash", {"command": "echo" + " " * 3000 + "a" * 200 + "z" * 3000}),
             ("Bash", {"command": "g" * 2500 + "\n" * 10 + "k" * 2500, "description": "왜"}),
             ("Edit", {"file_path": "x" * 250})]
    for tool, inp in cases:
        got, cut = permit.slim(tool, inp)
        a, b = permit.make_req("q", tool, got, cut), permit.make_req("q", tool, inp)
        assert a["desc"] == b["desc"] and a["why"] == b["why"] and a["always"] == b["always"] == "", tool


def test_answer_without_question():
    p = Permits()
    assert p.answer(SID, "allow") == "이미 끝난 물음이에요"


def test_answer_bad_behavior():
    p = Permits()
    th, got = ask_bg(p, SID, "Bash", {"command": "ls"})
    wait_until(lambda: p.pending(SID))
    assert p.answer(SID, "yes") == "behavior 는 allow · deny"
    assert p.answer(SID, None) == "behavior 는 allow · deny"
    assert p.pending(SID) is not None               # 아직 기다림
    p.answer(SID, "deny")
    th.join(5)


def test_answer_checks_question_id():
    # 기기가 늦게 보낸 답이 그새 바뀐 물음에 들어가지 않게
    p = Permits()
    th, got = ask_bg(p, SID, "Bash", {"command": "ls"})
    req = wait_until(lambda: p.pending(SID))
    assert p.answer(SID, "allow", qid=req["id"] + "9") == "이미 끝난 물음이에요"
    assert p.answer(SID, "allow", qid=req["id"]) is None
    th.join(5)
    assert got["r"]["behavior"] == "allow"


def test_one_question_per_session_at_a_time():
    p = Permits()
    th1, got1 = ask_bg(p, SID, "Bash", {"command": "one"})
    wait_until(lambda: p.pending(SID))
    th2, got2 = ask_bg(p, SID, "Bash", {"command": "two"})
    first = p.pending(SID)
    assert first["desc"] == "one"
    p.answer(SID, "allow")
    th1.join(5)
    second = wait_until(lambda: (p.pending(SID) or {}).get("desc") == "two" and p.pending(SID))
    assert second["id"] != first["id"]
    p.answer(SID, "deny")
    th2.join(5)
    assert got1["r"]["behavior"] == "allow" and got2["r"]["behavior"] == "deny"


def test_lone_surrogate_in_desc():
    p = Permits()
    th, got = ask_bg(p, SID, "Bash", {"command": "echo \ud83d", "description": "\udc00 설명"})
    req = wait_until(lambda: p.pending(SID))
    assert req["desc"] == "echo \ufffd" and req["why"] == "\ufffd 설명"
    p.answer(SID, "allow")
    th.join(5)
    assert got["r"]["updatedInput"]["command"] == "echo \ud83d"     # 실행할 입력은 그대로


def test_default_clock_is_monotonic():
    assert Permits().clock is time.monotonic          # 벽시계를 돌려도 마감이 안 흔들림


def test_deadline_counts_from_arrival():
    # 줄 서서 기다린 시간도 마감에 들어감 → 앞 물음이 시간 초과로 끝나도 뒤 물음이 5 분을 또 안 기다림
    p = Permits(wait_s=1.0)
    th1, got1 = ask_bg(p, SID, "Edit", {"file_path": "a"})
    wait_until(lambda: p.pending(SID))
    t0 = time.monotonic()
    th2, got2 = ask_bg(p, SID, "Edit", {"file_path": "b"})
    th1.join(5)
    th2.join(5)
    assert time.monotonic() - t0 < 1.6
    assert got1["r"]["message"] == permit.TIMEOUT and got2["r"]["message"] == permit.TIMEOUT
    assert p.pending(SID) is None


def test_cancel_denies_open_and_queued():
    # 클로드 차례가 끝나면 떠 있는 물음 · 줄 선 물음 모두 거절
    p = Permits()
    th1, got1 = ask_bg(p, SID, "Edit", {"file_path": "a"})
    req = wait_until(lambda: p.pending(SID))
    th2, got2 = ask_bg(p, SID, "Write", {"file_path": "b"})
    time.sleep(0.3)                                    # 둘째가 줄에 설 때까지
    p.cancel(SID)
    th1.join(5)
    th2.join(5)
    ended = {"behavior": "deny", "message": permit.ENDED}
    assert got1["r"] == ended and got2["r"] == ended
    assert p.pending(SID) is None
    assert p.answer(SID, "allow", qid=req["id"]) == permit.GONE
    th3, got3 = ask_bg(p, SID, "Edit", {"file_path": "c"})               # 다음 차례 물음은 그대로 뜸
    assert wait_until(lambda: p.pending(SID))["desc"] == "c"
    p.answer(SID, "allow")
    th3.join(5)
    assert got3["r"]["behavior"] == "allow"


def test_cancel_unknown_session_is_quiet():
    p = Permits()
    p.cancel("claude:nobody")
    p.cancel(SID)
    th, got = ask_bg(p, SID, "Edit", {"file_path": "a"})
    wait_until(lambda: p.pending(SID))
    p.answer(SID, "allow")
    th.join(5)
    assert got["r"]["behavior"] == "allow"


def test_question_id_random_prefix_per_start():
    # 뇌를 켤 때마다 다른 앞글자 → 재시작 전에 쌓인 기기 답이 새 물음에 안 맞음
    ids = []
    for _ in range(2):
        p = Permits()
        th, _ = ask_bg(p, SID, "Edit", {"file_path": "a"})
        ids.append(wait_until(lambda: p.pending(SID))["id"])
        p.answer(SID, "deny")
        th.join(5)
    for q in ids:
        assert re.fullmatch(re.escape(SID) + r":[0-9a-f]{6}-1", q), q
        assert gate.ok_id(q)
    assert ids[0] != ids[1]
    th, _ = ask_bg(p, SID, "Edit", {"file_path": "b"})
    wait_until(lambda: p.pending(SID))
    assert p.answer(SID, "allow", qid=ids[0]) == permit.GONE               # 옛 뇌의 물음 id
    p.answer(SID, "deny")
    th.join(5)


def test_auto_allows_without_asking(caplog):
    # 「다 허용」 = 물음을 만들지 않고 원래 입력 그대로 허용 + 기록
    caplog.set_level(logging.INFO, logger="hermes.permit")
    p = Permits(auto=lambda: True)
    inp = {"command": "rm build.log", "description": "지우기"}                # 1.5.0: 위험 명령 (rm -rf 등) 은 다 허용이어도 물음 (test_v150)
    assert p.ask(SID, "Bash", inp) == {"behavior": "allow", "updatedInput": inp}
    assert p.pending(SID) is None
    assert "다 허용으로 통과 Bash" in caplog.text
    assert "build.log" not in caplog.text                                  # 명령 내용은 안 남김


def test_auto_off_asks_as_before():
    flag = [False]
    p = Permits(auto=lambda: flag[0])
    th, got = ask_bg(p, SID, "Bash", {"command": "ls"})
    wait_until(lambda: p.pending(SID))
    p.answer(SID, "deny")
    th.join(5)
    assert got["r"]["behavior"] == "deny"
    flag[0] = True                                                         # 켜면 다음 물음부터 통과
    assert p.ask(SID, "Bash", {"command": "ls"})["behavior"] == "allow"
    assert p.pending(SID) is None
