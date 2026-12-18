import base64
import hashlib
import http.client
import io
import json
import logging
import re
import socket
import ssl
import time

import pytest

from hermes import devfw, gate, pair
from tests.helpers import wait_until
from tests.test_devfw import make_fw, put_fw


class FakeBrain:
    def __init__(self):
        self.calls = []
        self.title = "t"

    def settings(self):
        return {"pins": []}

    def set_settings(self, d):
        self.calls.append(("set", d))
        return None if "bad" not in d else "설정 값이 이상해요"

    def state(self):
        return {"v": "x", "now": 1.0, "sessions": [{"id": "echo:1", "state": "done", "title": self.title}]}

    def session(self, sid, n):
        self.calls.append(("session", sid, n))
        return {"id": sid, "feed": [], "more": False} if sid == "echo:1" else None

    def tell(self, sid, text):
        self.calls.append(("tell", sid, text))
        return ("sent", None) if sid == "echo:1" else ("error", "없는 세션이에요")

    def new(self, text, key=None):
        self.calls.append(("new", text) if key is None else ("new", text, key))
        return None

    def stop(self, sid):
        self.calls.append(("stop", sid))
        return "일하는 중이 아니에요"

    def answer(self, body):
        self.calls.append(("answer", body))
        return 409, {"ok": False, "error": "이미 끝난 물음이에요"}


def caller(gdir, port, token):
    ctx = ssl.create_default_context(cafile=str(gdir / "cert.pem"))
    ctx.check_hostname = False                    # 기기와 같음: 인증서 하나만 믿고 이름은 안 봄

    def call(method, path, body=None, tok=token, raw=None):
        c = http.client.HTTPSConnection("127.0.0.1", port, context=ctx, timeout=10)
        h = {"Content-Type": "application/json"}
        if tok is not None:
            h["X-Hermes-Token"] = tok
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        c.request(method, path, body=data, headers=h)
        r = c.getresponse()
        out = r.read()
        c.close()
        return r.status, (json.loads(out) if out else None)

    return call


@pytest.fixture
def srv(tmp_path):
    token = gate.init(tmp_path / "g", "192.0.2.9", 47620)
    brain = FakeBrain()
    s = gate.serve(brain, tmp_path / "g", "127.0.0.1", 0)
    yield caller(tmp_path / "g", s.server_address[1], token), brain, tmp_path / "g"
    s.shutdown()
    s.server_close()


@pytest.fixture
def bare(tmp_path):
    """열쇠만 있고 gate.json 은 시험이 정함 → (gdir, port)."""
    g = tmp_path / "g"
    gate.ensure_keys(g)
    made = []

    def start(host="127.0.0.1"):
        s = gate.serve(FakeBrain(), g, host, 0)
        made.append(s)
        return s

    yield g, start
    for s in made:
        s.shutdown()
        s.server_close()


def test_init_files(tmp_path):
    g = tmp_path / "g"
    token = gate.init(g, "192.0.2.9", 47620)
    conf = json.loads((g / "gate.json").read_text(encoding="utf-8"))
    assert token not in json.dumps(conf)                         # 토큰 원문은 gate.json 에 없음
    assert [d["name"] for d in conf["devices"]] == ["기기"]
    assert conf["devices"][0]["sha256"] == hashlib.sha256(token.encode()).hexdigest()
    nvs = (g / "device_nvs.csv").read_text(encoding="utf-8")
    assert "token,data,string," + token in nvs
    assert "url,data,string,https://192.0.2.9:47620" in nvs
    assert "cert,file,string," in nvs
    assert (g / "key.pem").exists() and (g / "cert.pem").exists()
    # 다시 부르면: 열쇠는 그대로, 「기기」 토큰만 새로 (옛 토큰은 끊김)
    fp = gate.fingerprint(g)
    token2 = gate.init(g, "192.0.2.9", 47620)
    conf = json.loads((g / "gate.json").read_text(encoding="utf-8"))
    assert token2 != token and gate.fingerprint(g) == fp
    assert [d["sha256"] for d in conf["devices"]] == [hashlib.sha256(token2.encode()).hexdigest()]


def test_any_paired_device_passes(srv):
    # 뇌가 켜진 뒤 짝 추가 → 재시작 없이 새 토큰도 통과
    call, _, g = srv
    tok2 = pair.add(g, "기기2")
    assert call("GET", "/api/state")[0] == 200
    assert call("GET", "/api/state", tok=tok2)[0] == 200


def test_unpaired_device_403_without_restart(srv):
    call, _, g = srv
    tok2 = pair.add(g, "기기2")
    assert call("GET", "/api/state", tok=tok2)[0] == 200
    assert pair.remove(g, "기기2")
    assert call("GET", "/api/state", tok=tok2)[0] == 403
    assert call("GET", "/api/state")[0] == 200                   # 남은 기기는 그대로


def test_old_gate_json_shape(bare):
    g, start = bare
    (g / "gate.json").write_text(json.dumps({"token_sha256": hashlib.sha256(b"old-token").hexdigest()}),
                                 encoding="utf-8")
    call = caller(g, start().server_address[1], "old-token")
    assert call("GET", "/api/state")[0] == 200
    assert call("GET", "/api/state", tok="x")[0] == 403


def test_no_gate_json_then_pair(bare):
    # 짝 맞춘 기기가 없어도 문은 켜짐 (모두 403) → 짝 추가하면 바로 통과
    g, start = bare
    port = start().server_address[1]
    assert caller(g, port, "x")("GET", "/api/state")[0] == 403
    tok = pair.add(g, "기기1")
    assert caller(g, port, tok)("GET", "/api/state")[0] == 200


def test_broken_gate_json_lets_nobody_in(srv):
    call, _, g = srv
    assert call("GET", "/api/state")[0] == 200
    (g / "gate.json").write_text("{broken", encoding="utf-8")
    assert call("GET", "/api/state")[0] == 403


def test_broken_gate_json_then_pair_again(srv):
    # 인증 쪽은 깨진 파일을 옮기지 않고 모두 막음 → 관리 동작 (pair.add) 이 옮기고 새로 시작
    call, _, g = srv
    (g / "gate.json").write_text("{broken", encoding="utf-8")
    assert call("GET", "/api/state")[0] == 403
    assert (g / "gate.json").read_text(encoding="utf-8") == "{broken"
    tok = pair.add(g, "기기2")
    assert call("GET", "/api/state", tok=tok)[0] == 200
    assert call("GET", "/api/state")[0] == 403                   # 옛 기기는 다시 짝 맞춰야 함


def closed_now(port, src=None):
    """새 연결이 1 초 안에 서버 쪽에서 닫히나."""
    c = socket.create_connection(("127.0.0.1", port), timeout=5, source_address=src)
    c.settimeout(3)
    t = time.monotonic()
    try:
        got = c.recv(1)
    except (ConnectionResetError, ConnectionAbortedError):
        got = b""
    except TimeoutError:
        got = None
    c.close()
    return got == b"" and time.monotonic() - t < 1


def test_ip_conn_max_closes_extra_from_same_ip(bare, monkeypatch):
    assert gate.IP_CONN_MAX == 8
    monkeypatch.setattr(gate, "IP_CONN_MAX", 2)
    g, start = bare
    tok = pair.add(g, "기기1")
    s = start()
    port = s.server_address[1]
    idle = [socket.create_connection(("127.0.0.1", port), timeout=5) for _ in range(2)]   # 악수 안 함 = 자리 차지
    try:
        idle[0].settimeout(0.3)
        with pytest.raises(TimeoutError):
            idle[0].recv(1)                                      # 자리 안이면 악수를 기다림
        assert closed_now(port)                                  # 같은 주소 셋째 = 바로 닫힘
        other = socket.create_connection(("127.0.0.1", port), timeout=5, source_address=("127.0.0.2", 0))
        try:
            other.settimeout(0.3)
            with pytest.raises(TimeoutError):
                other.recv(1)                                    # 다른 주소는 받음
        finally:
            other.close()
    finally:
        for c in idle:
            c.close()
    call = caller(g, port, tok)

    def ok():
        try:
            return call("GET", "/api/state")[0] == 200
        except (OSError, http.client.HTTPException):
            return False

    wait_until(ok)                                               # 자리가 풀리면 다시 받음
    wait_until(lambda: s.ip_conns == {})                         # 셈이 새지 않음


class FakeSrv:
    def __init__(self, host):
        self.server_address = (host, 47620)
        self.brain = FakeBrain()


def post_as(host, ip, path="/api/answer", body=b'{"id": "r1", "text": "a"}'):
    """Handler 만 떼어 POST 한 번 (서버 주소 · 보낸 쪽 주소를 바꿔 끼움) → (코드, 뇌)."""
    h = gate.Handler.__new__(gate.Handler)
    h.server, h.client_address, h.path = FakeSrv(host), (ip, 50000), path
    h.headers = {"Content-Length": str(len(body))}
    h.rfile = io.BytesIO(body)
    got = []
    h.out = lambda code, obj: got.append(code)
    h._post()
    return got[0], h.server.brain


def answered(brain):
    return [c for c in brain.calls if c[0] == "answer"]


def test_answer_from_same_pc_403(caplog):
    # 사내망 주소에 묶임: 같은 PC (서버 자신의 주소 · 127.x) 에서 온 허락 답은 막음
    with caplog.at_level(logging.WARNING, logger="hermes.gate"):
        for ip in ("192.0.2.5", "127.0.0.1", "127.8.9.1"):
            code, brain = post_as("192.0.2.5", ip)
            assert code == 403 and not answered(brain), ip
    assert any(r.name == "hermes.gate" for r in caplog.records)
    code, brain = post_as("192.0.2.5", "192.0.2.20")             # 다른 기기는 그대로
    assert code == 409 and answered(brain)


def test_answer_on_loopback_bind_allowed():
    # 루프백에 묶임 (시험 · 혼자 쓰기) = 지금처럼 받음
    code, brain = post_as("127.0.0.1", "127.0.0.1")
    assert code == 409 and answered(brain)


def test_same_pc_other_posts_allowed():
    code, brain = post_as("192.0.2.5", "192.0.2.5", "/api/tell", b'{"sid": "echo:1", "text": "x"}')
    assert code == 200 and ("tell", "echo:1", "x") in brain.calls


def test_conn_max_closes_extra(bare, monkeypatch):
    assert gate.CONN_MAX == 32
    monkeypatch.setattr(gate, "CONN_MAX", 3)
    g, start = bare
    tok = pair.add(g, "기기1")
    port = start().server_address[1]
    idle = [socket.create_connection(("127.0.0.1", port), timeout=5) for _ in range(3)]   # 악수 안 함 = 자리 차지
    try:
        idle[0].settimeout(0.3)
        with pytest.raises(TimeoutError):
            idle[0].recv(1)                                      # 자리 안이면 악수를 기다림
        extra = socket.create_connection(("127.0.0.1", port), timeout=5)
        extra.settimeout(3)
        t = time.monotonic()
        try:
            got = extra.recv(1)
        except (ConnectionResetError, ConnectionAbortedError):
            got = b""
        extra.close()
        assert got == b"" and time.monotonic() - t < 2          # 넘친 연결은 바로 닫힘
    finally:
        for c in idle:
            c.close()
    call = caller(g, port, tok)

    def ok():
        try:
            return call("GET", "/api/state")[0] == 200
        except (OSError, http.client.HTTPException):
            return False

    wait_until(ok)                                               # 자리가 풀리면 다시 받음


def test_fingerprint(tmp_path):
    g = tmp_path / "g"
    gate.ensure_keys(g)
    assert not (g / "gate.json").exists()                        # 토큰은 안 만듦
    fp = gate.fingerprint(g)
    assert re.fullmatch(r"[A-Za-z0-9_-]{43}", fp)
    der = ssl.PEM_cert_to_DER_cert((g / "cert.pem").read_text(encoding="utf-8"))
    assert fp == base64.urlsafe_b64encode(hashlib.sha256(der).digest()).rstrip(b"=").decode()
    gate.ensure_keys(g)                                          # 있으면 안 만듦
    assert gate.fingerprint(g) == fp
    gate.ensure_keys(tmp_path / "h")
    assert gate.fingerprint(tmp_path / "h") != fp


def test_lan_host(bare, monkeypatch, caplog):
    monkeypatch.setattr(gate, "lan_ip", lambda: "10.9.8.7")
    assert gate.bind_host("lan") == "10.9.8.7"
    assert gate.bind_host("127.0.0.1") == "127.0.0.1"
    monkeypatch.setattr(gate, "lan_ip", lambda: "127.0.0.1")     # 사내망을 못 찾음
    g, start = bare
    with caplog.at_level(logging.WARNING, logger="hermes.gate"):
        s = start("lan")
    assert s.server_address[0] == "127.0.0.1"
    assert any("127.0.0.1" in r.getMessage() for r in caplog.records if r.name == "hermes.gate")


def test_no_or_wrong_token_403(srv):
    call, _, _ = srv
    assert call("GET", "/api/state", tok=None)[0] == 403
    assert call("GET", "/api/state", tok="wrong")[0] == 403          # 머리말은 라틴 글자만 (한글이면 보내는 쪽에서 오류)


def test_too_many_wrong_tokens_429(srv):
    call, _, _ = srv
    for _ in range(10):
        call("GET", "/api/state", tok="x")
    assert call("GET", "/api/state")[0] == 429                   # 맞는 토큰도 잠시 막힘


def test_get_routes(srv):
    call, brain, _ = srv
    assert call("GET", "/api/settings") == (200, {"pins": []})
    st, body = call("GET", "/api/state?dev=1&on=1&idle=3")
    assert st == 200 and body["sessions"][0]["id"] == "echo:1"
    assert call("GET", "/api/session?id=echo:1&n=3")[0] == 200
    assert ("session", "echo:1", 3) in brain.calls
    assert call("GET", "/api/session?id=echo:2")[0] == 404
    assert call("GET", "/api/session?id=a..b")[0] == 400
    assert call("GET", "/api/session?id=echo:1&n=999")[0] == 200
    assert ("session", "echo:1", 30) in brain.calls
    assert call("GET", "/api/games")[0] == 404


def test_post_routes(srv):
    call, brain, _ = srv
    assert call("POST", "/api/tell", {"sid": "echo:1", "text": "안녕"}) == (200, {"ok": True, "how": "sent", "error": None})
    st, body = call("POST", "/api/tell", {"sid": "echo:9", "text": "안녕"})
    assert st == 409 and body["ok"] is False and body["error"] == "없는 세션이에요"
    assert call("POST", "/api/new", {"text": "새로"}) == (200, {"ok": True, "error": None})
    assert call("POST", "/api/stop", {"id": "echo:1"}) == (400, {"ok": False, "error": "일하는 중이 아니에요"})
    assert call("POST", "/api/answer", {"id": "r1", "text": "a"})[0] == 409
    assert call("POST", "/api/settings", {"pins": ["echo:1"]}) == (200, {"ok": True, "error": None})
    assert call("POST", "/api/settings", {"bad": 1})[0] == 400
    assert ("tell", "echo:1", "안녕") in brain.calls and ("new", "새로") in brain.calls


def test_bad_bodies_400(srv):
    call, _, _ = srv
    assert call("POST", "/api/tell", {"sid": "a..b", "text": "x"})[0] == 400
    assert call("POST", "/api/tell", {"sid": "a b", "text": "x"})[0] == 400
    assert call("POST", "/api/tell", raw=b"[1,2]")[0] == 400
    assert call("POST", "/api/tell", raw=b"{broken")[0] == 400
    assert call("POST", "/api/tell", raw=b"x" * (70 * 1024))[0] == 400


def test_nan_infinity_rejected(srv):
    # 기기의 cJSON 은 NaN · Infinity 를 못 읽음 → 받지도 저장하지도 않음
    call, brain, _ = srv
    for raw in (b'{"zoom": NaN}', b'{"zoom": Infinity}', b'{"zoom": -Infinity}', b'{"zoom": 1e999}'):
        assert call("POST", "/api/settings", raw=raw)[0] == 400
    assert not [c for c in brain.calls if c[0] == "set"]


def test_lone_surrogate_cleaned(srv):
    # 짝 없는 대리 문자 (\ud83d) 는 UTF-8 로 못 씀 → 들어올 때 U+FFFD 로
    call, brain, _ = srv
    assert call("POST", "/api/new", raw=b'{"text": "hi \\ud83d"}')[0] == 200
    assert call("POST", "/api/settings", raw=b'{"x\\udc00": ["a\\ud800"]}')[0] == 200
    assert ("new", "hi \ufffd") in brain.calls
    assert ("set", {"x\ufffd": ["a\ufffd"]}) in brain.calls


def test_out_survives_lone_surrogate(srv):
    call, brain, _ = srv
    brain.title = "bad \ud83d"
    st, body = call("GET", "/api/state")
    assert st == 200 and body["sessions"][0]["title"].startswith("bad ")


def test_unknown_post_404(srv):
    call, _, _ = srv
    assert call("POST", "/api/photo", {"x": 1})[0] == 404


def test_plain_http_gets_no_answer(tmp_path):
    gate.init(tmp_path / "g", "127.0.0.1", 0)
    s = gate.serve(FakeBrain(), tmp_path / "g", "127.0.0.1", 0)
    try:
        c = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=5)
        with pytest.raises((http.client.HTTPException, ConnectionError, OSError)):
            c.request("GET", "/api/state")
            c.getresponse().read()
    finally:
        s.shutdown()
        s.server_close()


def test_lan_ip_is_string():
    ip = gate.lan_ip()
    assert isinstance(ip, str) and ip.count(".") == 3


def test_answer_from_other_local_address_403(monkeypatch):
    # 같은 PC 가 다른 랜카드 주소 (예: VPN) 를 골라 붙어도 막음
    monkeypatch.setattr(gate, "local_ips", lambda: {"192.0.2.5", "198.51.100.7"})
    code, brain = post_as("192.0.2.5", "198.51.100.7")
    assert code == 403 and not answered(brain)


# ── 3 차: 펌웨어 새 판 (/dev/fw) · 고장 기록 (/dev/crash) ──

def dev_caller(gdir, port, token):
    """날 바이트로 주고받기 → (코드, 몸통 bytes, Content-Type)."""
    ctx = ssl.create_default_context(cafile=str(gdir / "cert.pem"))
    ctx.check_hostname = False

    def call(method, path, body=None, tok=token, headers=None):
        c = http.client.HTTPSConnection("127.0.0.1", port, context=ctx, timeout=10)
        h = dict(headers or {})
        if tok is not None:
            h["X-Hermes-Token"] = tok
        c.request(method, path, body=body, headers=h)
        r = c.getresponse()
        out = r.read()
        c.close()
        return r.status, out, r.getheader("Content-Type")

    return call


def head_only(gdir, port, token, path, headers):
    """머리말만 보내고 몸통은 안 보냄 (상한 · Transfer-Encoding 검사용) → 코드."""
    ctx = ssl.create_default_context(cafile=str(gdir / "cert.pem"))
    ctx.check_hostname = False
    c = http.client.HTTPSConnection("127.0.0.1", port, context=ctx, timeout=10)
    c.putrequest("POST", path)
    c.putheader("X-Hermes-Token", token)
    for k, v in headers.items():
        c.putheader(k, v)
    c.endheaders()
    st = c.getresponse().status
    c.close()
    return st


@pytest.fixture
def dev(tmp_path):
    """펌웨어 · 고장 기록 폴더를 임시로 넘긴 기기 문 → 이름표 묶음."""
    g = tmp_path / "g"
    token = gate.init(g, "192.0.2.9", 47620)
    fw, cr = tmp_path / "fw", tmp_path / "crash"
    s = gate.serve(FakeBrain(), g, "127.0.0.1", 0, fw_dir=fw, crash_dir=cr)
    port = s.server_address[1]

    class D:
        pass
    d = D()
    d.call, d.g, d.fw, d.crash, d.srv, d.port, d.token = dev_caller(g, port, token), g, fw, cr, s, port, token
    yield d
    s.shutdown()
    s.server_close()


def test_fw_info_and_bin(dev, caplog):
    data = make_fw("v3.0.1", 150_000)
    put_fw(dev.fw, "v3", data)
    sha = hashlib.sha256(data).hexdigest()
    with caplog.at_level(logging.INFO, logger="hermes.gate"):
        st, body, ct = dev.call("GET", "/dev/fw/info?chip=v3")
    assert st == 200 and ct.startswith("application/json")
    info = json.loads(body)
    assert info == devfw.fw_load(dev.fw, "v3")[2] and info["sha256"] == sha and info["size"] == 150_000
    assert set(info) == {"sha256", "size", "ver", "proj", "time", "date", "idf", "elf"}
    assert [r.getMessage() for r in caplog.records if "펌웨어" in r.getMessage()] == ["펌웨어 판 알림 기기 v3 v3.0.1"]
    caplog.clear()
    got = b""
    with caplog.at_level(logging.INFO, logger="hermes.gate"):
        while len(got) < len(data):
            st, part, ct = dev.call("GET", "/dev/fw/bin?chip=v3&sha=%s&off=%d&n=65536" % (sha, len(got)))
            assert st == 200 and ct == "application/octet-stream" and 1 <= len(part) <= 65536
            got += part
    assert got == data
    assert not [r for r in caplog.records if r.name == "hermes.gate"]   # 조각은 로그 안 남김
    st, part, _ = dev.call("GET", "/dev/fw/bin?chip=v3&sha=%s&off=%d&n=100" % (sha, len(data) - 10))
    assert st == 200 and part == data[-10:]                            # 끝 조각 = 남은 만큼
    st, part, _ = dev.call("GET", "/dev/fw/bin?n=1&off=5&sha=%s&chip=v3" % sha)   # 쿼리 순서는 상관없음
    assert st == 200 and part == data[5:6]


def test_fw_404_409(dev):
    assert dev.call("GET", "/dev/fw/info?chip=v3")[:2] == (404, b"")   # 올려 둔 판 없음 (빈 몸통)
    assert dev.call("GET", "/dev/fw/bin?chip=v3&sha=%s&off=0&n=1" % ("0" * 64))[0] == 404
    put_fw(dev.fw, "v1", make_fw("old"))
    assert dev.call("GET", "/dev/fw/info?chip=v3")[0] == 404
    assert dev.call("GET", "/dev/fw/info?chip=v1")[0] == 200
    st, body, _ = dev.call("GET", "/dev/fw/bin?chip=v1&sha=%s&off=0&n=1" % ("0" * 64))
    assert (st, body) == (409, b"")                                    # 다른 판 → 기기가 처음부터
    assert dev.call("GET", "/dev/fw/bin?chip=v1&sha=%s&off=-5&n=0" % ("0" * 64))[0] == 409   # sha 먼저 (관제탑 입구와 같은 순서)


def test_fw_file_changed_new_cache(dev):
    put_fw(dev.fw, "v3", make_fw("a", seed=1), mtime=1_700_000_000)
    old = json.loads(dev.call("GET", "/dev/fw/info?chip=v3")[1])["sha256"]
    new_data = make_fw("b", seed=2)
    put_fw(dev.fw, "v3", new_data, mtime=1_700_000_100)
    info = json.loads(dev.call("GET", "/dev/fw/info?chip=v3")[1])
    assert info["ver"] == "b" and info["sha256"] == hashlib.sha256(new_data).hexdigest() != old
    assert dev.call("GET", "/dev/fw/bin?chip=v3&sha=%s&off=0&n=10" % old)[0] == 409
    assert dev.call("GET", "/dev/fw/bin?chip=v3&sha=%s&off=0&n=10" % info["sha256"])[1] == new_data[:10]


def test_fw_bad_queries_400(dev):
    data = make_fw(size=1000)
    put_fw(dev.fw, "v3", data)
    sha = hashlib.sha256(data).hexdigest()
    b = "/dev/fw/bin?chip=v3&sha=%s" % sha
    for path in ("/dev/fw/info", "/dev/fw/info?chip=v2", "/dev/fw/info?chip=v33", "/dev/fw/info?chip=v3&x=1",
                 "/dev/fw/info?chip=v3&chip=v3", "/dev/fw/info?chip=V3",
                 b + "&off=0", b + "&n=1", "/dev/fw/bin?chip=v3&off=0&n=1", b + "&off=0&n=1&x=1",
                 b + "&off=0&n=0", b + "&off=0&n=65537", b + "&off=-1&n=1", b + "&off=1000&n=1",
                 b + "&off=x&n=1", b + "&off=0&n=123456789", "/dev/fw/bin?chip=v2&sha=%s&off=0&n=1" % sha):
        assert dev.call("GET", path)[0] == 400, path
    assert dev.call("GET", b + "&off=999&n=65536")[1] == data[999:]


def test_dev_routes_need_token(dev):
    put_fw(dev.fw, "v3", make_fw())
    for tok in (None, "wrong"):
        assert dev.call("GET", "/dev/fw/info?chip=v3", tok=tok)[0] == 403
        assert dev.call("GET", "/dev/fw/bin?chip=v3&sha=%s&off=0&n=1" % ("0" * 64), tok=tok)[0] == 403
        assert dev.call("POST", "/dev/crash?kind=log&id=00000001&chip=v3", b"x", tok=tok)[0] == 403
    assert not dev.crash.exists()
    for _ in range(8):
        dev.call("GET", "/dev/fw/info?chip=v3", tok="x")
    assert dev.call("GET", "/dev/fw/info?chip=v3")[0] == 429             # 틀린 토큰 막기도 같이


def test_crash_three_kinds(dev, caplog):
    info = json.dumps({"id": "00001234", "chip": "v3", "dev": "a1b2c3"}).encode()
    core = bytes(range(256)) * 1200                                      # 300 KB
    with caplog.at_level(logging.INFO, logger="hermes.gate"):
        for kind, body, ct in (("info", info, "application/json"), ("log", "부팅\n".encode(), "text/plain; charset=utf-8"),
                               ("core", core, "application/octet-stream")):
            st, out, rct = dev.call("POST", "/dev/crash?kind=%s&id=00001234&chip=v3" % kind, body,
                                    headers={"Content-Type": ct})
            assert (st, out) == (200, b'{"ok": true}') and rct.startswith("application/json"), kind
    d = dev.crash / "00001234"
    assert (d / "info.json").read_bytes() == info
    assert (d / "log.txt").read_bytes() == "부팅\n".encode()
    assert (d / "core.bin").read_bytes() == core
    assert (d / "from.txt").read_text(encoding="utf-8") == "기기\n"
    msgs = [r.getMessage() for r in caplog.records if r.name == "hermes.gate"]
    assert "고장 기록 받음 00001234 v3 core %d" % len(core) in msgs and len(msgs) == 3


def test_crash_bad_400(dev):
    q = "/dev/crash?kind=info&id=00000001&chip=v3"
    for path, body in ((q, b"not json"), (q, b"[1]"), (q, b""), (q, b'"x"'),
                       ("/dev/crash?kind=dump&id=00000001&chip=v3", b"x"),
                       ("/dev/crash?kind=log&id=0000001&chip=v3", b"x"),
                       ("/dev/crash?kind=log&id=0000000a&chip=v3", b"x"),
                       ("/dev/crash?kind=log&id=00000001&chip=v2", b"x"),
                       ("/dev/crash?kind=log&id=00000001", b"x"),
                       ("/dev/crash?kind=log&id=00000001&chip=v3&x=1", b"x")):
        assert dev.call("POST", path, body)[0] == 400, (path, body)
    assert not dev.crash.exists() or not any(dev.crash.iterdir())
    assert dev.call("GET", q)[0] == 404                                  # 고장 기록은 POST 만
    assert dev.call("POST", "/dev/fw/info?chip=v3", b"x")[0] == 404


def test_crash_413(dev):
    for kind, lim in devfw.CRASH.items():
        path = "/dev/crash?kind=%s&id=00000001&chip=v3" % kind
        assert head_only(dev.g, dev.port, dev.token, path, {"Content-Length": str(lim + 1)}) == 413, kind
    path = "/dev/crash?kind=log&id=00000001&chip=v3"
    assert head_only(dev.g, dev.port, dev.token, path, {"Transfer-Encoding": "chunked"}) == 413
    assert head_only(dev.g, dev.port, dev.token, path, {"Content-Length": "5", "Transfer-Encoding": "chunked"}) == 413
    assert not dev.crash.exists()
    st = dev.call("POST", "/dev/crash?kind=info&id=00000001&chip=v3", b"{" + b" " * 65534 + b"}")[0]
    assert st == 200                                                     # 상한 딱 = 받음


def test_crash_full_507_and_overwrite(dev):
    for i in range(devfw.CRASH_MAX):
        (dev.crash / ("%08d" % i)).mkdir(parents=True)
    st, body, _ = dev.call("POST", "/dev/crash?kind=log&id=90000000&chip=v3", b"x")
    assert (st, body) == (507, b"") and not (dev.crash / "90000000").exists()
    assert dev.call("POST", "/dev/crash?kind=log&id=00000003&chip=v1", b"first")[0] == 200   # 있던 묶음은 받음
    assert dev.call("POST", "/dev/crash?kind=log&id=00000003&chip=v1", b"second")[0] == 200  # 같은 칸 = 덮어씀
    assert (dev.crash / "00000003" / "log.txt").read_bytes() == b"second"


def test_crash_from_other_device(dev):
    tok2 = pair.add(dev.g, "hermes-2")
    assert dev.call("POST", "/dev/crash?kind=log&id=00000009&chip=v1", b"a", tok=tok2)[0] == 200
    assert dev.call("POST", "/dev/crash?kind=core&id=00000009&chip=v1", b"b")[0] == 200       # 나중 기기는 안 덮음
    assert (dev.crash / "00000009" / "from.txt").read_text(encoding="utf-8") == "hermes-2\n"


def test_seen(dev):
    assert dev.srv.seen_copy() == {}
    t = time.time()
    dev.call("GET", "/api/state")
    seen = dev.srv.seen_copy()
    assert list(seen) == ["기기"] and t - 1 <= seen["기기"] <= time.time()
    seen["가짜"] = 1.0                                                    # 사본
    assert "가짜" not in dev.srv.seen_copy()
    dev.call("GET", "/api/state", tok="wrong")
    assert list(dev.srv.seen_copy()) == ["기기"]                          # 틀린 토큰은 안 남김
    tok2 = pair.add(dev.g, "hermes-2")
    first = dev.srv.seen_copy()["기기"]
    time.sleep(0.02)
    dev.call("GET", "/dev/fw/info?chip=v3", tok=tok2)                     # /dev 도 (404 여도 토큰은 맞음)
    dev.call("GET", "/api/state")
    seen = dev.srv.seen_copy()
    assert set(seen) == {"기기", "hermes-2"} and seen["기기"] > first


# ── 3 차: QR 짝의 첫 연결 마감 ──

def untils(g):
    return {d["name"]: d.get("until") for d in json.loads((g / "gate.json").read_text(encoding="utf-8"))["devices"]}


def test_qr_first_connect_before_deadline_confirms(bare):
    g, start = bare
    s = start()
    port = s.server_address[1]
    t0 = time.time()
    tok = pair.add(g, "폰", wait_s=600, now=t0)
    s.clock = lambda: t0 + 599
    assert caller(g, port, tok)("GET", "/api/state")[0] == 200
    assert untils(g) == {"폰": None}                              # 첫 연결 = 확정 (마감 지움)
    s.clock = lambda: t0 + 10_000
    assert caller(g, port, tok)("GET", "/api/state")[0] == 200   # 확정된 기기는 마감 상관없음
    assert s.seen_copy()["폰"] == t0 + 10_000


def test_qr_first_connect_after_deadline_403(bare, caplog):
    g, start = bare
    s = start()
    port = s.server_address[1]
    t0 = time.time()
    usb = pair.add(g, "기기1")                                    # USB 굽기 = 마감 없음
    tok = pair.add(g, "폰", wait_s=600, now=t0)
    s.clock = lambda: t0 + 600
    with caplog.at_level(logging.WARNING, logger="hermes.gate"):
        st, body = caller(g, port, tok)("GET", "/api/state")
    assert (st, body) == (403, {})                               # 틀린 토큰과 같은 답
    assert any("마감" in r.getMessage() for r in caplog.records if r.name == "hermes.gate")
    assert len(s.fails["127.0.0.1"]) == 1                        # 틀린 토큰처럼 셈
    assert untils(g) == {"기기1": None, "폰": t0 + 600}          # 기기 문은 확정도 지우기도 안 함
    assert "폰" not in s.seen_copy()
    s.clock = lambda: t0 + 10_000
    assert caller(g, port, usb)("GET", "/api/state")[0] == 200   # 다른 기기는 그대로
    assert caller(g, port, tok)("GET", "/api/state")[0] == 403
    assert [d["name"] for d in pair.devices(g, now=t0 + 600)] == ["기기1"]   # 관리 쪽에서 지워짐


def test_qr_confirm_write_fail_still_lets_in(bare, monkeypatch):
    # 확정을 못 써도 이번 연결은 받음 → 다음 연결 때 다시 확정
    g, start = bare
    s = start()
    port = s.server_address[1]
    tok = pair.add(g, "폰", wait_s=600)
    real = pair.confirm

    def boom(*a):
        raise PermissionError("잠김")
    monkeypatch.setattr(pair, "confirm", boom)
    call = caller(g, port, tok)
    assert call("GET", "/api/state")[0] == 200
    assert untils(g)["폰"] is not None
    monkeypatch.setattr(pair, "confirm", real)
    assert call("GET", "/api/state")[0] == 200
    assert untils(g) == {"폰": None}


def test_default_dirs_under_data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_DATA", str(tmp_path / "hd"))
    g = tmp_path / "g"
    token = gate.init(g, "192.0.2.9", 47620)
    s = gate.serve(FakeBrain(), g, "127.0.0.1", 0)
    try:
        assert s.data("fw") == tmp_path / "hd" / "fw" and s.data("crash") == tmp_path / "hd" / "crash"
        call = dev_caller(g, s.server_address[1], token)
        assert call("POST", "/dev/crash?kind=log&id=00000001&chip=v3", b"x")[0] == 200
        assert (tmp_path / "hd" / "crash" / "00000001" / "log.txt").exists()
    finally:
        s.shutdown()
        s.server_close()
