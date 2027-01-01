import hashlib
import json
import os
import subprocess
import sys

import pytest

from hermes import __version__, config, update, winsetup
from tests.helpers import kill_pid, pid_alive, wait_until

API = "https://api.example/repos/o/r/releases/latest"


class FakeGet:
    """가짜 받기: 주소 → 내용. limit 을 넘으면 진짜처럼 ValueError. 부른 주소를 모음."""

    def __init__(self, pages):
        self.pages, self.calls = dict(pages), []

    def __call__(self, url, limit):
        self.calls.append(url)
        if url not in self.pages:
            raise OSError("404 %s" % url)
        v = self.pages[url]
        data = v if isinstance(v, bytes) else json.dumps(v).encode()
        if len(data) > limit:
            raise ValueError("너무 커요")
        return data


def release(tag, *names):
    return {"tag_name": tag, "assets": [{"name": n, "browser_download_url": "https://dl.example/" + n} for n in names]}


@pytest.fixture
def repo(monkeypatch):
    monkeypatch.setattr(update, "REPO", "o/r")
    monkeypatch.setattr(update, "API", "https://api.example")


@pytest.fixture(autouse=True)
def not_in_brain(monkeypatch):
    # 시험을 뇌가 띄운 세션에서 돌려도 같은 결과
    monkeypatch.delenv(update.IN_BRAIN, raising=False)


# ---- 받는 주소 (깃허브만) ----

class FakeResp:
    def __init__(self, url, data):
        self.url, self.data = url, data

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def geturl(self):
        return self.url

    def read(self, n=-1):
        return self.data if n < 0 else self.data[:n]


def test_http_get_github_only(monkeypatch):
    opened, moved = [], {}

    def urlopen(req, timeout):
        opened.append(req.full_url)
        return FakeResp(moved.get(req.full_url, req.full_url), b"ok")

    monkeypatch.setattr(update.urllib.request, "urlopen", urlopen)
    good = ["https://api.github.com/repos/o/r/releases/latest", "https://github.com/o/r/releases/download/v1/a.bin",
            "https://objects.githubusercontent.com/x", "https://release-assets.githubusercontent.com/x",
            "https://GitHub.com:443/x"]
    for u in good:
        assert update.http_get(u, 10) == b"ok"
    for bad in ("http://github.com/x", "https://evil.example/x", "https://github.com.evil.example/x",
                "https://github.com:8443/x", "https://github.com:abc/x", "file:///C:/x", "ftp://github.com/x"):
        with pytest.raises(ValueError):
            update.http_get(bad, 10)
    assert opened == good                                    # 나쁜 주소는 열지도 않음
    moved["https://github.com/r"] = "https://evil.example/r"     # 리다이렉트 끝이 깃허브 밖
    with pytest.raises(ValueError, match="넘겨졌"):
        update.http_get("https://github.com/r", 10)
    moved["https://github.com/s"] = "http://objects.githubusercontent.com/s"
    with pytest.raises(ValueError):
        update.http_get("https://github.com/s", 10)


# ---- 판 비교 · 최신 ----

def test_newer():
    assert update.newer("v1.2.0", "0.9.0")
    assert update.newer("0.9.1", "0.9")
    assert not update.newer("v0.9.0", "0.9.0")
    assert not update.newer("v1.0", "1.0.0")
    assert not update.newer("v0.8.10", "0.9.0")
    assert update.newer("v0.10.0", "0.9.9")                  # 글자 비교가 아니라 숫자
    for bad in ("junk", "", None, "v1.0.0-rc1", "1"):
        assert not update.newer(bad, "0.9.0")


def test_latest(repo):
    g = FakeGet({API: release("v1.0.0", "firmware.json", "hermes_v3.bin")})
    got = update.latest(g)
    assert g.calls == [API]
    assert got == {"tag": "v1.0.0", "assets": {"firmware.json": "https://dl.example/firmware.json",
                                                "hermes_v3.bin": "https://dl.example/hermes_v3.bin"}}


def test_latest_odd_tag(repo):
    # 태그는 스크립트에 들어가므로 모양이 다르면 거절
    for tag in ("v1.0.0'; calc", "main", None):
        with pytest.raises(ValueError):
            update.latest(FakeGet({API: release(tag)}))


def test_latest_without_repo(monkeypatch):
    monkeypatch.setattr(update, "REPO", "")
    with pytest.raises(update.NoRepo):
        update.latest(FakeGet({}))


# ---- 펌웨어 ----

def fw_release(bins, meta_patch=None):
    meta = {c: {"file": "hermes_%s.bin" % c, "size": len(b), "sha256": hashlib.sha256(b).hexdigest(), "ver": "v-" + c}
            for c, b in bins.items()}
    for c, kv in (meta_patch or {}).items():
        meta[c].update(kv)
    pages = {"https://dl.example/firmware.json": meta}
    pages.update({"https://dl.example/hermes_%s.bin" % c: b for c, b in bins.items()})
    assets = {"firmware.json": "https://dl.example/firmware.json"}
    assets.update({"hermes_%s.bin" % c: "https://dl.example/hermes_%s.bin" % c for c in bins})
    return assets, FakeGet(pages)


def test_fetch_firmware_ok(tmp_path):
    bins = {"v3": os.urandom(3000), "v1": os.urandom(2000)}
    assets, g = fw_release(bins)
    lines = update.fetch_firmware(tmp_path / "fw", assets, g)
    assert all(ok for ok, _ in lines) and len(lines) == 2
    for c, b in bins.items():
        assert (tmp_path / "fw" / ("hermes_%s.bin" % c)).read_bytes() == b
    assert not list((tmp_path / "fw").glob("*.tmp"))
    # 다시 부르면 안 받음
    g.calls.clear()
    lines = update.fetch_firmware(tmp_path / "fw", assets, g)
    assert all("이미" in t for _, t in lines) and g.calls == ["https://dl.example/firmware.json"]


def test_fetch_firmware_bad_sha_keeps_old(tmp_path):
    old = b"old" * 100
    (tmp_path / "fw").mkdir()
    (tmp_path / "fw" / "hermes_v3.bin").write_bytes(old)
    assets, g = fw_release({"v3": os.urandom(3000), "v1": os.urandom(2000)}, {"v3": {"sha256": "0" * 64}})
    lines = dict((t.split(":")[0], ok) for ok, t in update.fetch_firmware(tmp_path / "fw", assets, g))
    assert lines == {"펌웨어 v3": False, "펌웨어 v1": True}
    assert (tmp_path / "fw" / "hermes_v3.bin").read_bytes() == old
    assert not (tmp_path / "fw" / "hermes_v3.bin.tmp").exists()


def test_fetch_firmware_too_big(tmp_path):
    big = b"\0" * (update.FW_MAX + 1)
    # firmware.json 이 크다고 하면 받지도 않음
    assets, g = fw_release({"v3": big})
    ((ok, _),) = update.fetch_firmware(tmp_path / "fw", assets, g)
    assert not ok and "https://dl.example/hermes_v3.bin" not in g.calls
    # firmware.json 은 작다고 해도 실제로 크면 받는 중 끊김
    assets, g = fw_release({"v3": big}, {"v3": {"size": 100}})
    ((ok, _),) = update.fetch_firmware(tmp_path / "fw", assets, g)
    assert not ok and not (tmp_path / "fw" / "hermes_v3.bin").exists()


def test_fetch_firmware_odd_name(tmp_path):
    # firmware.json 이 파일 이름을 정하지 못함 (자료 폴더 밖으로 못 씀)
    assets, g = fw_release({"v3": b"x" * 500}, {"v3": {"file": "../evil.bin"}})
    ((ok, _),) = update.fetch_firmware(tmp_path / "fw", assets, g)
    assert not ok and not (tmp_path / "evil.bin").exists() and not (tmp_path / "fw" / "hermes_v3.bin").exists()


def test_fetch_firmware_chip_not_dict(tmp_path):
    # 칩 값이 dict 가 아니어도 죽지 않고 그 칩만 실패
    b = os.urandom(500)
    assets, g = fw_release({"v1": b})
    g.pages["https://dl.example/firmware.json"]["v3"] = "이상한 값"
    lines = update.fetch_firmware(tmp_path / "fw", assets, g)
    assert lines == [(False, "펌웨어 v3: firmware.json 이 이상해요 (안 씀)"), (True, "펌웨어 v1: 받음 (v-v1)")]
    g.pages["https://dl.example/firmware.json"]["v3"] = [1, 2]
    assert update.fetch_firmware(tmp_path / "fw", assets, g)[0][0] is False


def test_fetch_firmware_none_in_release(tmp_path):
    assert update.fetch_firmware(tmp_path / "fw", {}, FakeGet({})) == [(True, "이 판엔 기기 펌웨어가 없어요")]


# ---- 하루 한 번 확인 ----

def test_check_cached_a_day(tmp_path, repo):
    g = FakeGet({API: release("v9.0.0")})
    t = [1000.0]
    assert update.check(g, tmp_path, lambda: t[0]) == {"current": __version__, "latest": "v9.0.0", "newer": True}
    t[0] += update.DAY - 1
    update.check(g, tmp_path, lambda: t[0])
    assert len(g.calls) == 1
    t[0] += 2
    update.check(g, tmp_path, lambda: t[0])
    assert len(g.calls) == 2


def test_check_failure_also_cached(tmp_path, repo):
    g = FakeGet({})
    assert update.check(g, tmp_path, lambda: 5.0) == {"current": __version__, "latest": None, "newer": False}
    update.check(g, tmp_path, lambda: 6.0)
    assert len(g.calls) == 1


def test_check_new_version_asks_again(tmp_path, repo, monkeypatch):
    g = FakeGet({API: release("v9.0.0")})
    update.check(g, tmp_path, lambda: 5.0)
    monkeypatch.setattr(update, "__version__", "9.0.0")      # 업데이트한 뒤
    assert update.check(g, tmp_path, lambda: 6.0)["newer"] is False
    assert len(g.calls) == 2


# ---- 뇌 프로세스 ----

def sleeper():
    """프로세스 하나짜리 (가상 환경 python.exe 는 자식을 하나 더 띄우는 런처라 안 씀)."""
    return subprocess.Popen([os.path.join(os.environ["SystemRoot"], "System32", "ping.exe"), "-n", "60", "127.0.0.1"],
                            stdout=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def test_write_pid(tmp_path):
    update.write_pid(tmp_path)
    d = json.loads((tmp_path / "brain.pid").read_text(encoding="utf-8"))
    assert d == {"pid": os.getpid(), "created": update.proc_created(os.getpid())} and d["created"]


def test_stop_brain_kills_only_that_process(tmp_path):
    p = sleeper()
    try:
        created = update.proc_created(p.pid)
        (tmp_path / "brain.pid").write_text(json.dumps({"pid": p.pid, "created": created + 1}))
        assert update.stop_brain(tmp_path) is False             # 같은 번호의 다른 프로세스 → 안 끔
        assert pid_alive(p.pid)
        (tmp_path / "brain.pid").write_text(json.dumps({"pid": p.pid, "created": created}))
        assert update.stop_brain(tmp_path) is True
        wait_until(lambda: p.poll() is not None)
        assert update.stop_brain(tmp_path) is False             # 이미 끝남
    finally:
        kill_pid(p.pid)


def test_stop_brain_no_file(tmp_path):
    assert update.stop_brain(tmp_path) is False
    (tmp_path / "brain.pid").write_text("{깨짐")
    assert update.stop_brain(tmp_path) is False


# ---- hermes update ----

@pytest.fixture
def receipt(tmp_path):
    d = tmp_path / "tool"
    d.mkdir()
    (d / "uv-receipt.toml").write_text("[tool]\n")
    return d


def test_run_without_repo(tmp_path, receipt, monkeypatch):
    monkeypatch.setattr(update, "REPO", "")
    spawned = []
    lines = update.run(FakeGet({}), spawned.append, uv="uv.exe", prefix=receipt, data=tmp_path)
    assert lines == [(False, "저장소 주소가 아직 없어요 (update 를 못 해요)")] and not spawned


def test_run_not_uv_install(tmp_path, repo):
    spawned = []
    ((ok, text),) = update.run(FakeGet({}), spawned.append, uv="uv.exe", prefix=tmp_path, data=tmp_path)
    assert not ok and "INSTALL.md" in text and not spawned


def test_run_already_latest_fetches_firmware(tmp_path, repo, receipt):
    b = os.urandom(1000)
    assets, g = fw_release({"v3": b})
    g.pages[API] = {"tag_name": "v" + __version__,
                    "assets": [{"name": n, "browser_download_url": u} for n, u in assets.items()]}
    spawned = []
    lines = update.run(g, spawned.append, uv="uv.exe", prefix=receipt, data=tmp_path)
    assert lines[0] == (True, "이미 최신 (%s)" % __version__) and all(ok for ok, _ in lines)
    assert (tmp_path / "fw" / "hermes_v3.bin").read_bytes() == b and not spawned


def test_run_newer_writes_and_spawns_script(tmp_path, repo, receipt, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    monkeypatch.setattr(update, "stop_brain", lambda data=None: True)     # 켜져 있던 뇌를 끔 → 스크립트가 다시 켬
    spawned = []
    lines = update.run(FakeGet({API: release("v99.0.0")}), spawned.append, uv=r"X:\u v\uv.exe",
                       prefix=receipt, data=tmp_path)
    assert lines[0] == (True, "Collo 를 껐어요")
    assert lines[-1][0] and "v99.0.0" in lines[-1][1] and len(spawned) == 1
    script = spawned[0]
    try:
        raw = open(script, "rb").read()
        assert raw.startswith(b"\xef\xbb\xbf")                  # BOM (PowerShell 5.1)
        text = raw.decode("utf-8-sig")
        assert "'X:\\u v\\uv.exe' tool install --force --managed-python --python %d.%d" % sys.version_info[:2] in text
        assert "'https://github.com/o/r/archive/refs/tags/v99.0.0.zip'" in text
        assert "@(%d,%d)" % (os.getpid(), os.getppid()) in text
        assert "fw-fetch" in text and str(tmp_path / "update.log") in text
        assert str(winsetup.startup_lnk()) in text and "Start-Process" in text
        assert "Remove-Item -LiteralPath $PSCommandPath" in text
    finally:
        os.unlink(script)


def test_run_no_restart_and_parses(tmp_path, repo, receipt):
    spawned = []
    update.run(FakeGet({API: release("v99.0.0")}), spawned.append, uv="uv.exe", prefix=receipt, data=tmp_path,
               restart=False)
    script = spawned[0]
    try:
        assert "Start-Process" not in open(script, encoding="utf-8-sig").read()
        # PowerShell 이 문법 오류 없이 읽는지 (실행은 안 함)
        code, out = winsetup.call(winsetup.ps_args(
            "$e = $null; [void][Management.Automation.Language.Parser]::ParseFile(%s, [ref]$null, [ref]$e); $e.Count"
            % winsetup.q(script)), timeout=60)
        assert code == 0 and out.strip() == "0", out
    finally:
        os.unlink(script)


def test_run_brain_was_off_not_started(tmp_path, repo, receipt, monkeypatch):
    # 원래 꺼져 있던 뇌 (brain.pid 없음) 는 스크립트가 켜지 않음
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    spawned = []
    lines = update.run(FakeGet({API: release("v99.0.0")}), spawned.append, uv="uv.exe", prefix=receipt, data=tmp_path)
    assert len(lines) == 1 and lines[0][0]
    try:
        assert "Start-Process" not in open(spawned[0], encoding="utf-8-sig").read()
    finally:
        os.unlink(spawned[0])


def boom(script):
    raise OSError("막힘")


def test_run_spawn_fails(tmp_path, repo, receipt, monkeypatch):
    monkeypatch.setattr(update, "start_brain", lambda: pytest.fail("안 끈 뇌를 켜면 안 됨"))
    lines = update.run(FakeGet({API: release("v99.0.0")}), boom, uv="uv.exe", prefix=receipt, data=tmp_path)
    assert lines == [(False, "업데이트를 못 띄웠어요: 막힘")]


def test_run_spawn_fails_restarts_stopped_brain(tmp_path, repo, receipt, monkeypatch):
    started = []
    monkeypatch.setattr(update, "stop_brain", lambda data=None: True)
    monkeypatch.setattr(update, "start_brain", lambda: started.append(1) or True)
    lines = update.run(FakeGet({API: release("v99.0.0")}), boom, uv="uv.exe", prefix=receipt, data=tmp_path)
    assert lines == [(True, "Collo 를 껐어요"), (False, "업데이트를 못 띄웠어요: 막힘"), (True, "Collo 를 다시 켰어요")]
    assert started == [1]
    monkeypatch.setattr(update, "start_brain", lambda: False)
    lines = update.run(FakeGet({API: release("v99.0.0")}), boom, uv="uv.exe", prefix=receipt, data=tmp_path)
    assert lines[-1] == (False, "Collo 를 다시 못 켰어요 · PowerShell 에서 " + config.cmd("open"))


def test_start_brain_uses_logon_shortcut(tmp_path, monkeypatch):
    lnk = tmp_path / "Hermes brain.lnk"
    monkeypatch.setattr(winsetup, "startup_lnk", lambda: lnk)
    opened = []
    monkeypatch.setattr(os, "startfile", opened.append, raising=False)
    assert update.start_brain() is False and opened == []        # 바로 가기 없음
    lnk.write_bytes(b"")
    assert update.start_brain() is True and opened == [str(lnk)]


def test_run_refused_inside_brain(tmp_path, repo, receipt, monkeypatch):
    # 뇌가 띄운 AI 세션 안: 뇌를 끄면 뇌의 작업 묶음과 같이 update 도 죽음 → 아무것도 안 함
    monkeypatch.setenv(update.IN_BRAIN, "1")
    monkeypatch.setattr(update, "stop_brain", lambda data=None: pytest.fail("뇌를 끄면 안 됨"))
    g, spawned = FakeGet({API: release("v99.0.0")}), []
    assert update.run(g, spawned.append, uv="uv.exe", prefix=receipt, data=tmp_path) == \
        [(False, "Collo 가 연 AI 세션에서는 업데이트를 못 해요 · PowerShell 에서 " + config.cmd("update"))]
    assert g.calls == [] and not spawned
    # fw-fetch 는 뇌를 안 끄니 됨
    b = os.urandom(1000)
    assets, g = fw_release({"v3": b})
    g.pages[API] = {"tag_name": "v99.0.0", "assets": [{"name": n, "browser_download_url": u} for n, u in assets.items()]}
    assert all(ok for ok, _ in update.fw_fetch(g, tmp_path))
    assert (tmp_path / "fw" / "hermes_v3.bin").read_bytes() == b


def test_run_refuses_non_github_source(tmp_path, repo, receipt, monkeypatch):
    monkeypatch.setattr(update, "WEB", "http://github.com")
    monkeypatch.setattr(update, "stop_brain", lambda data=None: pytest.fail("뇌를 끄면 안 됨"))
    spawned = []
    ((ok, text),) = update.run(FakeGet({API: release("v99.0.0")}), spawned.append, uv="uv.exe", prefix=receipt,
                               data=tmp_path)
    assert not ok and "깃허브" in text and not spawned


def test_run_latest_fails(tmp_path, repo, receipt):
    ((ok, text),) = update.run(FakeGet({}), lambda s: None, uv="uv.exe", prefix=receipt, data=tmp_path)
    assert not ok and text.startswith("새 판을 못 봤어요")
