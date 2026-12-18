import hashlib
import json
import os
import struct

import pytest

from hermes import devfw


def make_fw(ver="v1.0", size=4096, seed=1, date="Dec 18 2026", tm="12:34:56", proj="hermes", idf="v5.5.6"):
    """합성 펌웨어: 머리 0xE9 + 32 바이트 뒤 앱 설명 (매직 · 판 · 이름 · 시각 · 날짜 · IDF · ELF sha)."""
    b = bytearray((i * 7 + seed) & 0xFF for i in range(size))
    b[0] = 0xE9
    d = bytearray(176)
    struct.pack_into("<I", d, 0, 0xABCD5432)
    for off, n, s in ((16, 32, ver), (48, 32, proj), (80, 16, tm), (96, 16, date), (112, 32, idf)):
        d[off:off + n] = s.encode().ljust(n, b"\0")[:n]
    d[144:176] = hashlib.sha256(b"elf%d" % seed).digest()
    b[32:32 + 176] = d
    return bytes(b)


def put_fw(fw_dir, chip, data, mtime=None):
    fw_dir.mkdir(parents=True, exist_ok=True)
    p = fw_dir / ("hermes_%s.bin" % chip)
    p.write_bytes(data)
    if mtime is not None:
        os.utime(p, (mtime, mtime))
    return p


def test_fw_load_info(tmp_path):
    data = make_fw("v2.3-rc1", 5000, idf="v5.5.6-dirty")
    put_fw(tmp_path, "v3", data)
    key, got, info = devfw.fw_load(tmp_path, "v3")
    assert got == data
    assert list(info) == ["sha256", "size", "ver", "proj", "time", "date", "idf", "elf"]
    assert info == {"sha256": hashlib.sha256(data).hexdigest(), "size": 5000, "ver": "v2.3-rc1", "proj": "hermes",
                    "time": "12:34:56", "date": "Dec 18 2026", "idf": "v5.5.6-dirty",
                    "elf": hashlib.sha256(b"elf1").hexdigest()}
    assert devfw.fw_load(tmp_path, "v1") is None                 # 없는 판
    assert devfw.fw_load(tmp_path, "v2") is None                 # 모르는 칩
    assert devfw.fw_load(tmp_path, "../v3") is None


@pytest.mark.parametrize("bad", ["head", "magic", "small", "big"])
def test_fw_load_rejects(tmp_path, bad):
    data = bytearray(make_fw())
    if bad == "head":
        data[0] = 0xEA
    elif bad == "magic":
        data[32] ^= 1
    elif bad == "small":
        data = data[:255]
    else:
        data = make_fw(size=devfw.FW_MAX + 1)
    put_fw(tmp_path, "v3", bytes(data))
    assert devfw.fw_load(tmp_path, "v3") is None


def test_fw_load_edges_ok(tmp_path):
    put_fw(tmp_path, "v3", make_fw(size=256))
    put_fw(tmp_path, "v1", make_fw(size=devfw.FW_MAX))
    assert devfw.fw_load(tmp_path, "v3")[2]["size"] == 256
    assert devfw.fw_load(tmp_path, "v1")[2]["size"] == devfw.FW_MAX


def test_fw_cache_and_refresh(tmp_path):
    put_fw(tmp_path, "v3", make_fw("a", seed=1), mtime=1_700_000_000)
    c1 = devfw.fw_load(tmp_path, "v3")
    assert devfw.fw_load(tmp_path, "v3") is c1                   # 같은 파일 = 캐시
    put_fw(tmp_path, "v3", make_fw("b", seed=2), mtime=1_700_000_100)   # 같은 크기 · 다른 시각
    c2 = devfw.fw_load(tmp_path, "v3")
    assert c2 is not c1 and c2[2]["ver"] == "b" and c2[2]["sha256"] != c1[2]["sha256"]
    put_fw(tmp_path, "v3", make_fw("c", size=6000, seed=3), mtime=1_700_000_100)   # 같은 시각 · 다른 크기
    assert devfw.fw_load(tmp_path, "v3")[2]["ver"] == "c"


def test_fw_summary(tmp_path):
    data = make_fw("v9")
    put_fw(tmp_path, "v3", data)
    assert devfw.fw_summary(tmp_path) == {
        "v3": {"ver": "v9", "size": 4096, "sha256": hashlib.sha256(data).hexdigest(), "date": "Dec 18 2026 12:34:56"},
        "v1": None}
    assert devfw.fw_summary(tmp_path / "없음") == {"v3": None, "v1": None}


def test_query():
    allowed = devfw.FW["/dev/fw/bin"]
    assert devfw.query("chip=v3&sha=%s&off=0&n=10" % ("a" * 64), allowed) == {
        "chip": "v3", "sha": "a" * 64, "off": "0", "n": "10"}
    assert devfw.query("", allowed) == {}
    for bad in ("chip=v3&x=1", "chip=v3&chip=v1", "chip=v33", "sha=" + "a" * 65, "off=123456789",
                "&".join("chip=v3" for _ in range(9))):
        with pytest.raises(ValueError):
            devfw.query(bad, allowed)


def test_crash_save_kinds(tmp_path):
    info = json.dumps({"id": "00001234", "dev": "a1b2c3"}).encode()
    assert devfw.crash_save(tmp_path, "info", "00001234", "v3", info, "기기") == "ok"
    assert devfw.crash_save(tmp_path, "log", "00001234", "v3", b"line 1\nline 2\n", "기기") == "ok"
    assert devfw.crash_save(tmp_path, "core", "00001234", "v3", bytes(range(256)) * 100, "기기") == "ok"
    d = tmp_path / "00001234"
    assert (d / "info.json").read_bytes() == info                # 펌웨어가 보낸 그대로 (고치지 않음)
    assert (d / "log.txt").read_bytes() == b"line 1\nline 2\n"
    assert (d / "core.bin").read_bytes() == bytes(range(256)) * 100
    assert sorted(x.name for x in d.iterdir()) == ["core.bin", "from.txt", "info.json", "log.txt"]
    assert devfw.crash_count(tmp_path) == 1


def test_crash_save_bad_values(tmp_path):
    ok = b'{"a": 1}'
    bads = [("dump", "00000001", "v3", ok), ("info", "0000001", "v3", ok), ("info", "0000000a", "v3", ok),
            ("info", "000000001", "v3", ok), ("info", "00000001", "v2", ok), ("info", "00000001", "v3", b""),
            ("info", "00000001", "v3", b"not json"), ("info", "00000001", "v3", b"[1, 2]"),
            ("info", "00000001", "v3", b"[" * 60000),("log", "00000001", "v3", b"x" * (256 * 1024 + 1)),
            ("core", "00000001", "v1", b"x" * ((1 << 20) + 1)), ("info", "00000001", "v3", b"{" + b" " * 65535 + b"}")]
    for kind, cid, chip, body in bads:
        with pytest.raises(ValueError):
            devfw.crash_save(tmp_path, kind, cid, chip, body)
    assert not tmp_path.exists() or devfw.crash_count(tmp_path) == 0
    assert devfw.crash_save(tmp_path, "log", "00000001", "v1", b"x" * (256 * 1024)) == "ok"   # 상한 딱 = 받음


def test_crash_overwrite_same_slot(tmp_path):
    devfw.crash_save(tmp_path, "log", "00000005", "v3", b"first")
    devfw.crash_save(tmp_path, "log", "00000005", "v3", b"second")
    d = tmp_path / "00000005"
    assert (d / "log.txt").read_bytes() == b"second"
    assert not list(d.glob("*.tmp"))


def test_crash_from_txt_first_only(tmp_path):
    devfw.crash_save(tmp_path, "log", "00000007", "v3", b"a", "기기 1")
    devfw.crash_save(tmp_path, "core", "00000007", "v3", b"b", "다른 기기")
    assert (tmp_path / "00000007" / "from.txt").read_text(encoding="utf-8") == "기기 1\n"
    devfw.crash_save(tmp_path, "log", "00000008", "v3", b"a", "두\n줄")
    assert (tmp_path / "00000008" / "from.txt").read_text(encoding="utf-8") == "두 줄\n"   # 한 줄로
    devfw.crash_save(tmp_path, "log", "00000009", "v3", b"a")
    assert not (tmp_path / "00000009" / "from.txt").exists()


def test_crash_full(tmp_path):
    for i in range(devfw.CRASH_MAX - 1):
        (tmp_path / ("%08d" % i)).mkdir()
    (tmp_path / "그냥 파일.txt").write_text("x", encoding="utf-8")   # 파일은 안 셈
    assert devfw.crash_count(tmp_path) == devfw.CRASH_MAX - 1
    assert devfw.crash_save(tmp_path, "log", "90000000", "v3", b"a") == "ok"    # 100 번째 묶음은 받음
    assert devfw.crash_save(tmp_path, "log", "90000001", "v3", b"a") == "full"
    assert not (tmp_path / "90000001").exists()
    assert devfw.crash_save(tmp_path, "core", "90000000", "v3", b"b") == "ok"   # 있던 묶음은 계속 받음
    assert devfw.crash_count(tmp_path) == devfw.CRASH_MAX
    assert devfw.crash_count(tmp_path / "없음") == 0
