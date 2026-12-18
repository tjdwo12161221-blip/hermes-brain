import json
import threading

from hermes import config


def test_defaults_without_file(tmp_path):
    c = config.Config(tmp_path / "config.json")
    assert c.get("gate_port") == 47620
    assert c.get("gate_host") == "lan"
    assert c.agent("claude") == {"on": True}
    assert c.agent("gemini") == {"on": True, "consent": False}
    assert c.agent("echo") == {"on": False}


def test_set_persists(tmp_path):
    p = tmp_path / "config.json"
    config.Config(p).set("gate_port", 5555)
    assert config.Config(p).get("gate_port") == 5555


def test_set_agent_persists_and_keeps_other_keys(tmp_path):
    p = tmp_path / "config.json"
    config.Config(p).set_agent("gemini", consent=True)
    c = config.Config(p)
    assert c.agent("gemini") == {"on": True, "consent": True}
    assert c.agent("claude") == {"on": True}


def test_partial_file_merges_with_defaults(tmp_path):
    p = tmp_path / "config.json"
    p.write_text(json.dumps({"agents": {"echo": {"on": True}}, "new_agent": "gemini"}), encoding="utf-8")
    c = config.Config(p)
    assert c.agent("echo") == {"on": True}
    assert c.agent("claude") == {"on": True}
    assert c.get("new_agent") == "gemini"
    assert c.get("gate_port") == 47620


def test_broken_file_gives_defaults(tmp_path):
    p = tmp_path / "config.json"
    p.write_text("{깨짐", encoding="utf-8")
    assert config.Config(p).get("gate_port") == 47620


def test_get_returns_copy(tmp_path):
    c = config.Config(tmp_path / "config.json")
    d = c.get("device")
    d["x"] = 1
    assert c.get("device") == {}


def test_data_dir_from_env(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_DATA", str(tmp_path / "hd"))
    assert config.data_dir() == tmp_path / "hd"
    assert (tmp_path / "hd").is_dir()
    assert config.gate_dir() == tmp_path / "hd" / "gate"
    assert config.work_dir() == tmp_path / "hd" / "work"
    assert config.agent_store("claude") == tmp_path / "hd" / "agents" / "claude" / "sessions.json"


def test_data_dir_default_is_hermes_brain(tmp_path, monkeypatch):
    # 관제탑 hermes-data 와 안 섞이게 %USERPROFILE%\hermes-brain (진짜 홈 대신 tmp)
    monkeypatch.delenv("HERMES_DATA", raising=False)
    monkeypatch.setattr(config.Path, "home", lambda: tmp_path)
    assert config.data_dir() == tmp_path / "hermes-brain"
    assert (tmp_path / "hermes-brain").is_dir()


def test_defaults_2nd(tmp_path):
    # 기기 문은 사내망, 클로드 허락 기준은 PC 설정 따름 (None)
    assert config.DEFAULTS["gate_host"] == "lan"
    assert "claude_mode" in config.DEFAULTS and config.DEFAULTS["claude_mode"] is None
    c = config.Config(tmp_path / "config.json")
    assert c.get("claude_mode") is None
    c.set("claude_mode", "default")                     # 시험 때만
    assert config.Config(tmp_path / "config.json").get("claude_mode") == "default"


def test_write_atomic_leaves_no_tmp(tmp_path):
    p = tmp_path / "a" / "b.txt"
    config.write_atomic(p, "가나다")
    assert p.read_text(encoding="utf-8") == "가나다"
    assert not (tmp_path / "a" / "b.txt.tmp").exists()


def test_write_atomic_retries_while_open(tmp_path):
    p = tmp_path / "x.txt"
    p.write_text("a", encoding="utf-8")
    f = open(p, encoding="utf-8")                 # 윈도우: 열려 있으면 바꿔치기가 막힘
    threading.Timer(0.2, f.close).start()
    config.write_atomic(p, "b")
    assert p.read_text(encoding="utf-8") == "b"


def test_write_atomic_lone_surrogate(tmp_path):
    p = tmp_path / "x.txt"
    config.write_atomic(p, "a\ud83db")                # 짝 없는 대리 문자도 저장은 됨 (깨진 글자로)
    assert p.read_text(encoding="utf-8").startswith("a")


def test_clean_text():
    assert config.clean_text("hi \ud83d") == "hi \ufffd"
    assert config.clean_text("ok \U0001f600") == "ok \U0001f600"
    assert config.clean_text({"k\udc00": ["v\ud800", 1, None]}) == {"k\ufffd": ["v\ufffd", 1, None]}


def test_set_keeps_changes_made_by_other_process(tmp_path):
    # 뇌가 도는 중 hermes echo on · 손 편집 → 기기가 설정을 보내도 덮어쓰지 않음
    p = tmp_path / "config.json"
    brain = config.Config(p)
    config.Config(p).set_agent("echo", on=True)
    d = json.loads(p.read_text(encoding="utf-8"))
    d["agents"]["gemini"]["consent"] = True
    p.write_text(json.dumps(d), encoding="utf-8")
    brain.set("device", {"zoom": 1})
    got = json.loads(p.read_text(encoding="utf-8"))
    assert got["agents"]["echo"]["on"] is True and got["agents"]["gemini"]["consent"] is True
    assert got["device"] == {"zoom": 1}
    brain.set_agent("claude", on=False)
    got = json.loads(p.read_text(encoding="utf-8"))
    assert got["agents"]["echo"]["on"] is True and got["agents"]["claude"]["on"] is False


def test_reads_pick_up_file_changes(tmp_path):
    # 밖에서 켠 동의가 다시 켜지 않아도 먹음
    p = tmp_path / "config.json"
    brain = config.Config(p)
    assert brain.agent("gemini")["consent"] is False
    config.Config(p).set_agent("gemini", consent=True)
    assert brain.agent("gemini")["consent"] is True
    config.Config(p).set("new_agent", "gemini")
    assert brain.get("new_agent") == "gemini"


def test_broken_file_while_running_keeps_last_good(tmp_path):
    p = tmp_path / "config.json"
    brain = config.Config(p)
    config.Config(p).set_agent("echo", on=True)
    assert brain.agent("echo")["on"] is True
    p.write_text("{쓰는 중", encoding="utf-8")              # 손 편집 중 반쯤 저장된 파일
    assert brain.agent("echo")["on"] is True


def test_no_allow_all_in_defaults():
    # 「다 허용」 은 뇌 메모리에만 (설정 파일로 켜지지 않게)
    assert "allow_all" not in config.DEFAULTS


def test_account_agents_and_del_agent(tmp_path):
    # 더한 클로드 계정 = agents.claude2 … {on, name, dir}. 없는 키 = 기본값 (옛 설정 파일 그대로)
    p = tmp_path / "config.json"
    p.write_text(json.dumps({"agents": {"claude2": {"on": True, "name": "회사", "dir": "C:\\x\\.claude-work"}}}),
                 encoding="utf-8")
    c = config.Config(p)
    assert c.agent("claude") == {"on": True}
    assert c.agent("claude2") == {"on": True, "name": "회사", "dir": "C:\\x\\.claude-work"}
    c.del_agent("claude2")
    assert config.Config(p).agent("claude2") == {} and "claude2" not in json.loads(p.read_text(encoding="utf-8"))["agents"]
    c.del_agent("claude9")                                 # 없는 것 = 그대로
    assert config.Config(p).agent("gemini") == {"on": True, "consent": False}
