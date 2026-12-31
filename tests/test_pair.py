import hashlib
import json
import logging

import pytest

from hermes import pair


def test_add_remove_devices(tmp_path):
    g = tmp_path / "g"
    t1 = pair.add(g, "기기1")
    t2 = pair.add(g, "기기2")
    assert t1 != t2 and len(t1) >= 40
    devs = pair.devices(g)
    assert [d["name"] for d in devs] == ["기기1", "기기2"]
    assert all(set(d) == {"name", "added"} and isinstance(d["added"], int) for d in devs)   # 해시는 안 줌
    raw = (g / "gate.json").read_text(encoding="utf-8")
    assert t1 not in raw and t2 not in raw                       # 토큰 원문은 저장 안 함
    conf = json.loads(raw)
    assert conf["devices"][0]["sha256"] == hashlib.sha256(t1.encode()).hexdigest()
    with pytest.raises(ValueError):
        pair.add(g, "기기1")                                     # 같은 이름
    assert pair.remove(g, "기기1") is True
    assert pair.remove(g, "기기1") is False
    assert [d["name"] for d in pair.devices(g)] == ["기기2"]


def test_devices_empty_and_old_shape(tmp_path):
    g = tmp_path / "g"
    assert pair.devices(g) == []                                 # gate.json 없음
    g.mkdir()
    old = hashlib.sha256(b"old").hexdigest()
    (g / "gate.json").write_text(json.dumps({"token_sha256": old}), encoding="utf-8")
    assert [d["name"] for d in pair.devices(g)] == ["기기"]      # 1 차 모양 = 「기기」 하나
    pair.add(g, "새것")
    conf = json.loads((g / "gate.json").read_text(encoding="utf-8"))
    assert [d["name"] for d in conf["devices"]] == ["기기", "새것"]
    assert conf["devices"][0]["sha256"] == old                   # 옛 기기는 그대로 통과


def test_load_skips_bad_entries(tmp_path):
    # 손 편집으로 이상해진 줄은 건너뜀 (해시 비교가 글자 때문에 터지지 않게)
    g = tmp_path / "g"
    g.mkdir()
    good = hashlib.sha256(b"t").hexdigest()
    (g / "gate.json").write_text(json.dumps({"devices": [
        {"name": "a", "sha256": good}, {"name": "b", "sha256": "한글" * 32}, {"name": "c"}, "x",
        {"name": 3, "sha256": good}]}), encoding="utf-8")
    assert [d["name"] for d in pair.load(g)] == ["a"]
    (g / "gate.json").write_text("[1]", encoding="utf-8")
    with pytest.raises(ValueError):
        pair.load(g)


def test_nvs_csv_shape(tmp_path):
    g = tmp_path / "g"
    p = pair.nvs_csv(g, "TOK", "192.0.2.10", 47620)
    assert p == g / "device_nvs.csv"
    assert p.read_text(encoding="utf-8") == (
        "key,type,encoding,value\nhermes,namespace,,\ntoken,data,string,TOK\n"
        "cert,file,string,%s\nurl,data,string,https://192.0.2.10:47620\n" % (g / "cert.pem"))


def test_qr_text_order_and_escape():
    t = pair.qr_text("hermes-pc", "192.0.2.10", 47620, "tok", "fp", "my;wifi", "p\\a:s,s")
    assert t == ("HERMES:v=1;n=hermes-pc;i=192.0.2.10;p=47620;k=tok;f=fp;"
                 "s=my\\;wifi;w=p\\\\a\\:s\\,s;;")
    assert pair.qr_text("a;b", "1.2.3.4", 1, "k", "f").startswith("HERMES:v=1;n=a\\;b;")
    assert pair.qr_text("n", "1.2.3.4", 1, "k", "f").endswith(";s=;w=;;")   # 와이파이 없음도 칸은 있음


def test_qr_png_is_png(tmp_path):
    p = pair.qr_png(pair.qr_text("n", "1.2.3.4", 1, "k", "f", "사내 와이파이", "pw"), tmp_path / "q.png")
    assert p == tmp_path / "q.png"
    assert p.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


NETSH = """
There is 1 interface on the system:

    Name                   : Wi-Fi
    Description            : Intel(R) Wi-Fi 6 AX201 160MHz
    State                  : connected
    AP BSSID               : 12:34:56:78:9a:bc
    BSSID                  : 12:34:56:78:9a:bc
    SSID                   : Home:5G
    Network type           : Infrastructure
"""


def test_current_ssid():
    calls = []

    def run(args):
        calls.append(args)
        return 0, NETSH

    assert pair.current_ssid(run=run) == "Home:5G"              # BSSID 줄 무시, 값 안의 : 는 그대로
    assert calls == [["netsh", "wlan", "show", "interfaces"]]
    assert pair.current_ssid(run=lambda a: (0, "    BSSID : 12:34\n")) == ""
    assert pair.current_ssid(run=lambda a: (1, NETSH)) == ""      # netsh 실패


def test_nvs_cleanup(tmp_path):
    g = tmp_path / "g"
    assert pair.nvs_cleanup(g) is False                          # 없음 (폴더도 없음)
    p = pair.nvs_csv(g, "TOK", "192.0.2.10", 47620)
    assert pair.nvs_cleanup(g) is True and not p.exists()        # 토큰 원문이 든 파일 지움
    assert pair.nvs_cleanup(g) is False
    assert "굽고 나면 지울 것" in pair.nvs_csv.__doc__


def bads(g):
    return sorted(g.glob("gate.json.bad-*"))


BROKEN = [b"{broken", b"[1]", b"\xff\xfe{"]                     # 깨진 JSON · 모양 틀림 · UTF-8 아님


@pytest.mark.parametrize("raw", BROKEN)
def test_broken_gate_json_devices_moves_and_resets(tmp_path, caplog, raw):
    g = tmp_path / "g"
    g.mkdir()
    (g / "gate.json").write_bytes(raw)
    with caplog.at_level(logging.WARNING, logger="hermes.pair"):
        assert pair.devices(g) == []
    assert not (g / "gate.json").exists()
    [b] = bads(g)
    assert b.read_bytes() == raw                                 # 원본은 그대로 남김
    assert any(r.name == "hermes.pair" and r.levelno == logging.WARNING for r in caplog.records)


def test_broken_gate_json_add_and_remove(tmp_path):
    g = tmp_path / "g"
    g.mkdir()
    (g / "gate.json").write_text("{broken", encoding="utf-8")
    assert pair.remove(g, "기기1") is False                      # 없는 이름 (오류 아님)
    assert len(bads(g)) == 1
    (g / "gate.json").write_text("{broken", encoding="utf-8")   # 같은 초에 또 깨져도 덮어쓰지 않음
    tok = pair.add(g, "기기1")                                   # 「이미 있는 이름」 이 아님
    assert len(bads(g)) == 2
    conf = json.loads((g / "gate.json").read_text(encoding="utf-8"))
    assert [d["sha256"] for d in conf["devices"]] == [hashlib.sha256(tok.encode()).hexdigest()]


# ── 3 차: QR 짝의 첫 연결 마감 (until) ──

def raw_devs(g):
    return json.loads((g / "gate.json").read_text(encoding="utf-8"))["devices"]


def test_qr_until_and_confirm(tmp_path):
    g = tmp_path / "g"
    t = pair.add(g, "폰", wait_s=600, now=1000.0)
    pair.add(g, "usb", now=1000.0)                               # USB 굽기 = 마감 없음
    by = {d["name"]: d for d in raw_devs(g)}
    assert by["폰"]["until"] == 1600.0 and "until" not in by["usb"]
    assert pair.devices(g, now=1100.0) == [{"name": "폰", "added": 1000, "until": 1600},
                                           {"name": "usb", "added": 1000}]
    sha = hashlib.sha256(t.encode()).hexdigest()
    assert pair.confirm(g, "폰", "0" * 64) is False              # 다른 해시 (같은 이름 새 짝) 는 안 건드림
    assert pair.confirm(g, "폰", sha) is True
    assert pair.confirm(g, "폰", sha) is False                   # 이미 확정
    assert pair.confirm(g, "없음") is False
    assert all("until" not in d for d in raw_devs(g))
    assert [d["name"] for d in pair.devices(g, now=1e9)] == ["폰", "usb"]   # 확정되면 마감 상관없음


def test_prune_only_expired_unconfirmed(tmp_path):
    g = tmp_path / "g"
    pair.add(g, "늦음", wait_s=600, now=1000.0)                  # 마감 1600
    pair.add(g, "기다림", wait_s=600, now=1500.0)                # 마감 2100
    pair.add(g, "확정", wait_s=600, now=1000.0)
    assert pair.confirm(g, "확정")
    pair.add(g, "usb", now=1000.0)
    assert pair.prune(g, now=1599.0) == []                       # 마감 전 = 그대로
    assert pair.prune(g, now=1600.0) == ["늦음"]                 # 마감 그 순간부터 지남
    assert [d["name"] for d in raw_devs(g)] == ["기다림", "확정", "usb"]
    assert [d["name"] for d in pair.devices(g, now=2200.0)] == ["확정", "usb"]   # devices 도 지움
    assert pair.prune(g, now=1e9) == []


def test_add_same_name_after_deadline(tmp_path):
    g = tmp_path / "g"
    pair.add(g, "폰", wait_s=600, now=1000.0)
    with pytest.raises(ValueError):
        pair.add(g, "폰", now=1500.0)                            # USB 굽기 = 기다리는 QR 을 안 밀어냄
    t2 = pair.add(g, "폰", wait_s=600, now=1700.0)               # 마감 지난 것은 지우고 다시 짝
    [d] = raw_devs(g)
    assert d["sha256"] == hashlib.sha256(t2.encode()).hexdigest() and d["until"] == 2300.0


def test_load_skips_bad_until(tmp_path):
    g = tmp_path / "g"
    g.mkdir()
    sha = hashlib.sha256(b"t").hexdigest()
    (g / "gate.json").write_text(
        '{"devices": [{"name": "a", "sha256": "%s", "until": "x"}, {"name": "b", "sha256": "%s", "until": NaN},'
        ' {"name": "c", "sha256": "%s", "until": Infinity}, {"name": "d", "sha256": "%s", "until": 1e300},'
        ' {"name": "e", "sha256": "%s", "until": 5.5}]}' % ((sha,) * 5), encoding="utf-8")
    assert [(d["name"], d["until"]) for d in pair.load(g)] == [("e", 5.5)]
    assert pair.devices(g, now=1.0) == [{"name": "e", "added": 0, "until": 5}]
    assert pair.devices(g, now=6.0) == []                        # 지나면 지워짐 (이상한 줄도 같이 빠짐)
    assert raw_devs(g) == []


def test_load_does_not_move(tmp_path):
    # 인증 쪽 (gate) 이 쓰는 load 는 옮기지 않고 오류 → 모두 막음
    g = tmp_path / "g"
    g.mkdir()
    (g / "gate.json").write_text("{broken", encoding="utf-8")
    with pytest.raises(ValueError):
        pair.load(g)
    assert (g / "gate.json").exists() and not bads(g)
