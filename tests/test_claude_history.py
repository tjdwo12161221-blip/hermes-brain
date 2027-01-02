import json
import os
import time

from hermes.agents import claude_history as ch

SID = "11111111-2222-3333-4444-555555555555"


def U(text, cwd="C:\\proj\\a", ts="2026-12-18T01:00:00.000Z", **kw):
    return {"type": "user", "message": {"role": "user", "content": text}, "cwd": cwd, "timestamp": ts, **kw}


def R(tool_id="t1"):
    return {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": tool_id,
                                                                        "content": "결과"}]}, "cwd": "C:\\proj\\a"}


def A(text=None, stop="end_turn", tool=False, ts="2026-12-18T01:00:05.000Z", cwd="C:\\proj\\a", **kw):
    c = []
    if text:
        c.append({"type": "text", "text": text})
    if tool:
        c.append({"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "dir"}})
    return {"type": "assistant", "message": {"role": "assistant", "content": c, "stop_reason": stop},
            "cwd": cwd, "timestamp": ts, **kw}


def END():
    return {"type": "system", "subtype": "stop_hook_summary", "cwd": "C:\\proj\\a"}


def write(cdir, recs, sid=SID, key="C--proj-a", age=None):
    p = cdir / "projects" / key / (sid + ".jsonl")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in recs), encoding="utf-8")
    if age is not None:
        t = time.time() - age
        os.utime(p, (t, t))
    return p


def sid_n(i):
    return "00000000-0000-0000-0000-%012d" % i


def test_recent_newest_first_limit_and_skips(tmp_path):
    for i in range(5):
        write(tmp_path, [U("일 %d" % i), A("답 %d" % i)], sid=sid_n(i), age=100 * (5 - i))   # 4 가 새것
    w = "C:\\brain\\work"
    write(tmp_path, [U("뇌 세션", cwd=w), A("답", cwd=w)], sid=sid_n(9), key="C--brain-work", age=1)
    write(tmp_path, [U("이름 다른 폴더", cwd=w), A("답", cwd=w)], sid=sid_n(8), key="other", age=2)
    write(tmp_path, [{"type": "last-prompt", "lastPrompt": ""}], sid=sid_n(7), age=3)                # 말 없는 기록
    sub = tmp_path / "projects" / "C--proj-a" / sid_n(4) / "subagents" / "agent-x.jsonl"            # 하위 에이전트 기록
    sub.parent.mkdir(parents=True)
    sub.write_text(json.dumps(U("하위")) + "\n", encoding="utf-8")
    rows = ch.recent(tmp_path, limit=3, skip_cwds=("C:\\brain\\work",))
    assert [r["id"] for r in rows] == [sid_n(4), sid_n(3), sid_n(2)]
    assert set(rows[0]) == {"id", "title", "cwd", "mtime", "state"}
    assert rows[0]["title"] == "일 4" and rows[0]["cwd"] == "C:\\proj\\a" and rows[0]["state"] == "done"
    assert len(ch.recent(tmp_path, limit=40)) == 7                 # skip 없으면 뇌 세션 둘도 (말 없는 기록 · 하위는 빼고)
    assert [r["id"] for r in ch.recent(tmp_path, limit=2, skip_cwds=("C:\\brain\\work",), skip_ids={sid_n(4)})] == \
        [sid_n(3), sid_n(2)]                                       # 읽기 전에 뺌 → limit 를 채움


def test_title_custom_then_summary_then_first_prompt(tmp_path):
    long = "첫   말이\n아주 " + "길" * 80
    p = write(tmp_path, [U(long), A("답"), {"type": "custom-title", "customTitle": "내가 붙인 이름"}], sid=sid_n(1))
    assert ch.info(p)["title"] == "내가 붙인 이름"
    p = write(tmp_path, [{"type": "summary", "summary": "옛 요약 제목", "leafUuid": "x"}, U(long), A("답")], sid=sid_n(2))
    assert ch.info(p)["title"] == "옛 요약 제목"
    p = write(tmp_path, [{"type": "custom-title", "customTitle": "New session"}, U(long), A("답")], sid=sid_n(3))
    t = ch.info(p)["title"]
    assert t.startswith("첫 말이 아주 길") and len(t) == 60 and t.endswith("…") and "\n" not in t


def test_title_from_head_when_tail_has_none(tmp_path, monkeypatch):
    monkeypatch.setattr(ch, "CHUNK", 64)
    monkeypatch.setattr(ch, "INFO_BYTES", 1000)                    # 끝 조금만 읽음 → 제목은 앞에서
    recs = [{"type": "custom-title", "customTitle": "앞에 있는 이름"}, U("처음 말")]
    recs += [x for i in range(20) for x in (U("말 %d" % i), A("답 %d" % i))]
    p = write(tmp_path, recs)
    d = ch.info(p)
    assert d["title"] == "앞에 있는 이름" and d["text"] == "답 19" and d["ask"] == "말 19"


def test_state_working_and_done(tmp_path):
    base = [U("하나"), A("끝", stop="end_turn")]
    assert ch.info(write(tmp_path, base, sid=sid_n(1), age=1))["state"] == "done"
    open_tool = base + [U("둘"), A("볼게요", stop="tool_use", tool=True), R()]
    d = ch.info(write(tmp_path, open_tool, sid=sid_n(2), age=1))
    assert d["state"] == "working" and d["start"] is not None and d["ask"] == "둘"
    assert ch.info(write(tmp_path, open_tool, sid=sid_n(3), age=3600))["state"] == "done"   # 오래 조용 = 끝난 것
    hook_end = base + [U("셋"), A("다 했어요", stop=None), END()]
    assert ch.info(write(tmp_path, hook_end, sid=sid_n(4), age=1))["state"] == "done"
    stopped = base + [U("넷"), A(stop="tool_use", tool=True), U("[Request interrupted by user]")]
    assert ch.info(write(tmp_path, stopped, sid=sid_n(5), age=1))["state"] == "done"
    waiting = base + [U("다섯")]
    d = ch.info(write(tmp_path, waiting, sid=sid_n(6), age=1))
    assert d["state"] == "working" and d["text"] == ""


def test_info_cache_follows_file(tmp_path):
    p = write(tmp_path, [U("하나")], age=1)
    assert ch.info(p)["state"] == "working"
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps(A("다 됨")) + "\n")
    d = ch.info(p)
    assert d["state"] == "done" and d["text"] == "다 됨"


def test_feed_people_and_answers_only(tmp_path):
    recs = [
        {"type": "custom-title", "customTitle": "이름"},
        U("첫 질문"),
        A(stop="tool_use", tool=True),
        R(),
        A("첫 답"),
        END(),
        U("<command-name>/cost</command-name>"),
        U("숨은 말", isMeta=True),
        U("하위 말", isSidechain=True),
        A("하위 답", isSidechain=True),
        U("This session is being continued … (요약)", isCompactSummary=True),
        {"type": "system", "subtype": "compact_boundary", "content": "압축"},
        U([{"type": "text", "text": "둘째 질문"}, {"type": "image", "source": {"type": "base64", "data": "AAAA"}}]),
        A("생각 중에 한 말", stop="tool_use", tool=True),
        R(),
        A("둘째 답"),
        END(),
    ]
    p = write(tmp_path, recs)
    d = ch.feed(p, n=5)
    assert d == {"id": SID, "more": False, "feed": [
        {"me": "둘째 질문", "me_imgs": [], "items": [{"t": "생각 중에 한 말", "final": False}, {"t": "둘째 답", "final": True}]},
        {"me": "첫 질문", "me_imgs": [], "items": [{"t": "첫 답", "final": True}]},
    ]}
    one = ch.feed(p, n=1)
    assert [t["me"] for t in one["feed"]] == ["둘째 질문"] and one["more"] is True


def test_feed_open_turn_not_final_and_api_error(tmp_path):
    p = write(tmp_path, [U("하나"), A("한 말", stop="tool_use", tool=True), R()], sid=sid_n(1), age=1)
    assert ch.feed(p)["feed"][0]["items"] == [{"t": "한 말", "final": False}]
    err = A("API Error: overloaded", stop=None, isApiErrorMessage=True)
    p = write(tmp_path, [U("둘"), err], sid=sid_n(2), age=1)
    assert ch.feed(p)["feed"][0]["items"] == [{"t": "[오류] AI 쪽이 바빠 멈췄어요 · 잠시 뒤 「이어서 해 줘」 라고 보내 보세요 (API Error: overloaded)", "final": True}]
    assert ch.info(p)["state"] == "stalled"


def test_reverse_read_across_chunks_and_big_tool_lines(tmp_path, monkeypatch):
    big = {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1",
                                                                     "content": "x" * (ch.BIG_LINE + 10)}]}}
    recs = [x for i in range(30) for x in (U("말 %d" % i), A(stop="tool_use", tool=True), big, A("답 %d" % i))]
    p = write(tmp_path, recs)
    whole = ch.feed(p, n=4)
    ch._cache.clear()
    monkeypatch.setattr(ch, "CHUNK", 97)                           # 줄 중간에서 잘리는 작은 조각
    assert ch.feed(p, n=4) == whole
    assert [t["me"] for t in whole["feed"]] == ["말 29", "말 28", "말 27", "말 26"]
    assert whole["feed"][0]["items"] == [{"t": "답 29", "final": True}]


def test_big_user_prompt_line_still_read(tmp_path):
    long = "긴 말 " + "가" * (ch.BIG_LINE // 2)                       # utf-8 로 BIG_LINE 넘음
    p = write(tmp_path, [U("앞"), A("앞 답"), U(long), A("답")])
    assert ch.feed(p)["feed"][0]["me"] == long


def test_cwd_is_session_folder_not_cd_subfolder(tmp_path, monkeypatch):
    # 세션 중 하위 폴더로 cd → 끝줄 cwd 는 하위 폴더. claude 는 폴더키 (projects/C--proj-a) 로 찾으니 세션을 연 폴더를 씀
    sub = "C:\\proj\\a\\sub"
    recs = [U("시작"), A("답"), U("하위에서", cwd=sub), A("하위 답", cwd=sub)]
    assert ch.info(write(tmp_path, recs, sid=sid_n(1)))["cwd"] == "C:\\proj\\a"
    # 키가 맞는 cwd 가 끝 쪽에 없으면 앞부분에서
    monkeypatch.setattr(ch, "CHUNK", 64)
    monkeypatch.setattr(ch, "INFO_BYTES", 600)
    recs = [U("시작"), A("답")] + [x for i in range(20) for x in (U("말 %d" % i, cwd=sub), A("답 %d" % i, cwd=sub))]
    recs.append({"type": "custom-title", "customTitle": "끝에 있는 이름"})     # 제목은 끝에서 찾아도 cwd 는 앞에서
    d = ch.info(write(tmp_path, recs, sid=sid_n(2)))
    assert (d["cwd"], d["title"], d["ask"]) == ("C:\\proj\\a", "끝에 있는 이름", "말 19")
    # 키가 맞는 게 없으면 (긴 경로를 claude 가 줄임 등) 첫 cwd
    monkeypatch.undo()
    recs = [U("시작", cwd="D:\\x"), A("답", cwd="D:\\x"), U("하위", cwd="D:\\x\\y"), A("답", cwd="D:\\x\\y")]
    assert ch.info(write(tmp_path, recs, sid=sid_n(3), key="shortened-key"))["cwd"] == "D:\\x"


def test_find(tmp_path):
    assert ch.find(tmp_path, SID) is None
    a = write(tmp_path, [U("하나")], key="k1", age=50)
    assert ch.find(tmp_path, SID) == a
    b = write(tmp_path, [U("하나")], key="k2", age=1)
    a.unlink()
    assert ch.find(tmp_path, SID) == b                             # 알던 경로가 없어지면 다시 찾음
    for bad in ("", "*", "../x", "a b", "x" * 81, None):
        assert ch.find(tmp_path, bad) is None


def test_lone_surrogate_cleaned(tmp_path):
    p = tmp_path / "projects" / "k" / (SID + ".jsonl")
    p.parent.mkdir(parents=True)
    p.write_text('{"type":"user","message":{"role":"user","content":"hi \\ud83d"},"cwd":"C:\\\\a"}\n'
                 '{"type":"assistant","message":{"content":[{"type":"text","text":"ok \\udc00"}],"stop_reason":"end_turn"}}\n',
                 encoding="utf-8")
    d = ch.feed(p)
    json.dumps(d, ensure_ascii=False).encode("utf-8")
    assert d["feed"][0]["me"] == "hi \ufffd" and ch.info(p)["text"] == "ok \ufffd"


def test_feed_reads_further_back_when_asked_for_more(tmp_path, monkeypatch):
    """도구 출력이 커서 읽기 한도 안에 차례가 적어도, 차례를 더 달라면 (위로 더 올리면) 더 거슬러 읽음."""
    monkeypatch.setattr(ch, "FEED_BYTES", 3000)
    monkeypatch.setattr(ch, "FEED_TURN_BYTES", 3000)
    monkeypatch.setattr(ch, "CHUNK", 1024)
    big = "x" * 2500
    recs = []
    for i in range(6):
        out = R(); out["message"]["content"][0]["content"] = big
        recs += [U("질문 %d" % i), A("일함", stop="tool_use", tool=True), out, A("답 %d" % i), END()]
    p = write(tmp_path, recs)
    few = ch.feed(p, n=1)
    assert [t["me"] for t in few["feed"]] == ["질문 5"] and few["more"] is True
    all6 = ch.feed(p, n=6)
    assert [t["me"] for t in all6["feed"]] == ["질문 %d" % i for i in range(5, -1, -1)]
    assert all6["more"] is False


def test_feed_skips_rewound_branch(tmp_path):
    """앱에서 말을 되돌려 고쳐 보내면 기록엔 옛 가지도 남음 → 세션 화면엔 지금 이어지는 가지만 (압축 지점은 logicalParentUuid)."""
    def link(recs):
        prev = None
        for i, r in enumerate(recs):
            r.setdefault("uuid", "u%d" % i)
            if "parentUuid" not in r:
                r["parentUuid"] = prev
            prev = r["uuid"]
        return recs
    base = link([U("첫 질문"), A("첫 답"), END()])
    boundary = {"type": "system", "subtype": "compact_boundary", "content": "압축", "uuid": "cb", "parentUuid": None,
                "logicalParentUuid": base[-1]["uuid"]}
    after = link([U("압축 뒤 질문"), A("압축 뒤 답"), END()])
    after[0]["parentUuid"] = "cb"
    fork = after[-1]["uuid"]
    old = [dict(U("되돌린 말"), uuid="o1", parentUuid=fork), dict(A("되돌린 답"), uuid="o2", parentUuid="o1"),
           dict(END(), uuid="o3", parentUuid="o2")]
    new = [dict(U("고쳐 보낸 말"), uuid="n1", parentUuid=fork), dict(A("고친 답"), uuid="n2", parentUuid="n1"),
           dict(END(), uuid="n3", parentUuid="n2")]
    p = write(tmp_path, base + [boundary] + after + old + new)
    d = ch.feed(p, n=10)
    assert [t["me"] for t in d["feed"]] == ["고쳐 보낸 말", "압축 뒤 질문", "첫 질문"]


def test_feed_same_parent_across_compaction_is_not_rewind(tmp_path):
    """압축 무렵 새 말이 압축 앞 옛 줄을 부모로 적히는 일이 있음 → 그 사이 차례는 그대로 보임."""
    recs = [dict(U("앞 질문"), uuid="a1", parentUuid="x"), dict(A("앞 답"), uuid="a2", parentUuid="a1"),
            dict(END(), uuid="a3", parentUuid="a2"),
            {"type": "system", "subtype": "compact_boundary", "content": "압축", "uuid": "cb", "parentUuid": None,
             "logicalParentUuid": "a3"},
            dict(U("압축 뒤 질문", isCompactSummary=False), uuid="b1", parentUuid="x"), dict(A("압축 뒤 답"), uuid="b2", parentUuid="b1"),
            dict(END(), uuid="b3", parentUuid="b2")]
    p = write(tmp_path, recs)
    assert [t["me"] for t in ch.feed(p, n=5)["feed"]] == ["압축 뒤 질문", "앞 질문"]


def test_feed_shows_progress_only_while_working(tmp_path):
    """도구 사이 중간 보고는 「생각」 칸에 요약 글로 남음 → 일하는 차례에만 중간 글로, 끝나면 「글」 칸 답만. 빈 생각 칸은 안 셈."""
    def AT(think, tool=True):
        c = [{"type": "thinking", "thinking": think, "signature": "x"}]
        if tool:
            c.append({"type": "tool_use", "id": "t" + think[:2], "name": "Bash", "input": {}})
        return {"type": "assistant", "message": {"role": "assistant", "content": c, "stop_reason": "tool_use" if tool else "end_turn"}}
    recs = [U("앞 질문"), AT("앞 차례 중간 보고"), A("앞 답"), END(), U("지금 질문"), AT(""), AT("파일을 찾는 중")]
    p = write(tmp_path, recs)
    f = ch.feed(p, n=2)["feed"]
    assert f[0]["items"] == [{"t": "파일을 찾는 중", "final": False}]
    assert [x["t"] for x in f[1]["items"]] == ["앞 답"]


def test_feed_machine_text_becomes_one_short_line(tmp_path):
    # 1.4.16: 앱이 끼워 넣은 <system-reminder> 는 빼고, 사람이 안 쓴 말은 「↳ …」 한 줄
    sr = "<system-reminder>\nLinked sessions now: a = b\n</system-reminder>\n"
    recs = [
        U(sr + "Background (from the session that started this one):\n사례집 이어서 정리\n둘째 줄", turnOrigin="host_synthetic"), A("네"),
        U(sr + "표 고쳐 줘", turnOrigin="human"), A("고침"),
        U("<system-reminder>\n[SYSTEM NOTIFICATION]\n<task-notification><summary>Agent \"검토\" finished</summary></task-notification>\n"
          "</system-reminder>", turnOrigin="task_notification"), A("검토 끝"),
        U("<system-reminder><task-notification><summary>Stop hook feedback</summary></task-notification>\n"
          "Stop hook blocking error from command \"Stop\": [Hermes 기기] 답: 남은 일 보기\n</system-reminder>", turnOrigin="task_notification"),
        A("남은 일"),
        U('Another Claude session sent a message:\n<cross-session-message from="local_x" from-name="부모">\n새 규칙 알림\n'
          '</cross-session-message>'), A("알겠어요"),
        U(sr), A("끝"),
    ]
    p = write(tmp_path, recs)
    me = [t["me"] for t in reversed(ch.feed(p, 20)["feed"])]
    assert me == ["↳ 넘겨받은 지시 · 사례집 이어서 정리", "표 고쳐 줘", "↳ 자동 알림 · Agent \"검토\" finished",
                  "↳ 기기에서 · 남은 일 보기", "↳ 부모 세션이 보낸 말 · 새 규칙 알림", "↳ 자동 알림"]


def test_feed_question_pick_becomes_my_line(tmp_path):
    # 1.4.18: AskUserQuestion 에 고른 답 = 「↳ 고른 답 · …」 내 말 자리 한 줄, 그 뒤 답은 그 아래
    ask = {"type": "assistant", "message": {"role": "assistant", "stop_reason": "tool_use", "content": [
        {"type": "text", "text": "어느 판으로 할까요?"},
        {"type": "tool_use", "id": "q1", "name": "AskUserQuestion", "input": {"questions": [{"question": "판", "options": []}]}}]},
        "cwd": "C:\\proj\\a", "timestamp": "2026-12-18T01:00:05.000Z"}
    ans = {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "q1", "content":
           'User has answered your questions: "판"="한국어판, 러시아어판". You can now continue with the user\'s answers in mind.'}]},
           "cwd": "C:\\proj\\a"}
    p = write(tmp_path, [U("브로셔 만들어"), ask, ans, A("두 판 만들게요")])
    feed = list(reversed(ch.feed(p, 20)["feed"]))
    assert [t["me"] for t in feed] == ["브로셔 만들어", "↳ 고른 답 · 한국어판, 러시아어판"]
    assert [x["t"] for x in feed[1]["items"]] == ["두 판 만들게요"]


def test_feed_sent_files_show_while_question_waits(tmp_path):
    # 1.4.20: 데스크톱 앱 SendUserFile 로 보낸 그림 = 그 차례 "files" (질문 기다리는 동안에도), 폴더 기준 경로는 전체로
    send = {"type": "assistant", "message": {"role": "assistant", "stop_reason": "tool_use", "content": [
        {"type": "tool_use", "id": "s1", "name": "SendUserFile", "input": {"files": ["C:\\out\\비교.png", "sub\\표.pdf", "C:\\out\\비교.png"]}}]},
        "cwd": "C:\\proj\\a", "timestamp": "2026-12-18T01:00:05.000Z"}
    ask = {"type": "assistant", "message": {"role": "assistant", "stop_reason": "tool_use", "content": [
        {"type": "tool_use", "id": "q1", "name": "AskUserQuestion", "input": {"questions": [{"question": "판", "options": []}]}}]},
        "cwd": "C:\\proj\\a", "timestamp": "2026-12-18T01:00:06.000Z"}
    p = write(tmp_path, [U("그림 보내 줘"), send, R("s1"), ask])
    t = ch.feed(p, 1)["feed"][0]
    assert t["files"] == ["C:\\out\\비교.png", os.path.normpath("C:\\proj\\a\\sub\\표.pdf")]
    assert ch.feed(write(tmp_path, [U("하나"), A("답")], sid=sid_n(2)), 1)["feed"][0].get("files") is None
