import hashlib
import json
import re
import struct
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import release  # noqa: E402

from hermes import __version__, update, winsetup  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


# ---- INSTALL.md ----

def test_fill():
    assert release.fill("a {REPO} b {TAG} {TAG}", "o/r", "v1.0.0") == "a o/r b v1.0.0 v1.0.0"
    with pytest.raises(ValueError, match="OTHER"):
        release.fill("{REPO} {OTHER}", "o/r", "v1.0.0")


def test_install_md_fills_and_blocks_are_ascii():
    text = release.fill((ROOT / "INSTALL.md").read_text(encoding="utf-8"), "o/r", "v" + __version__)
    assert "https://github.com/o/r/archive/refs/tags/v%s.zip" % __version__ in text
    blocks = re.findall(r"```powershell\n(.*?)```", text, re.S)
    assert len(blocks) >= 6
    for b in blocks:                        # 블록이 ASCII 면 .ps1 로 저장할 때 인코딩이 안 깨짐
        assert b.isascii(), b
    assert re.search(r"'[0-9a-f]{64}'", blocks[1]), "uv sha256 자리"


def test_install_md_blocks_parse(tmp_path):
    # 흉내 설치가 안 돌리는 블록 (업데이트 · 지우기) 도 PowerShell 문법은 맞는지 (실행은 안 함)
    text = release.fill((ROOT / "INSTALL.md").read_text(encoding="utf-8"), "o/r", "v" + __version__)
    files = []
    for i, b in enumerate(re.findall(r"```powershell\n(.*?)```", text, re.S)):
        files.append(tmp_path / ("b%d.ps1" % i))
        files[-1].write_text(b, encoding="utf-8-sig")
    code, out = winsetup.call(winsetup.ps_args("; ".join(
        "$e = $null; [void][Management.Automation.Language.Parser]::ParseFile(%s, [ref]$null, [ref]$e); $e.Count"
        % winsetup.q(f) for f in files)), timeout=60)
    assert code == 0 and out.split() == ["0"] * len(files), out


# ---- 개인 정보 ----

def test_scan_finds_private(tmp_path):
    bad = {                                   # 이 파일이 스스로 걸리지 않게 이어 붙여 만듦
        "a.py": "p = r'C:" + "\\Users\\someone\\x'",
        "b.md": "주소 192.168" + ".1.23",          # 예시 값 (실제 주소 아님)
        "c.txt": "ts 100.64" + ".0.1",
        "d.txt": "node.tail" + "abcdef.ts" + ".net",
        "e.txt": "tok mgst" + "_abc",
        "f.txt": "메일 someone" + "@gmail.com",
        "g.txt": "/c/Users" + "/someone/x",
    }
    for n, t in bad.items():
        (tmp_path / n).write_text(t, encoding="utf-8")
    (tmp_path / "ok.py").write_text("host = '10.9.8.7'  # 시험 주소\nhome = '%USERPROFILE%'\n", encoding="utf-8")
    found = release.scan(tmp_path, sorted(bad) + ["ok.py", "없음.txt"])
    assert sorted({n for n, _, _ in found}) == sorted(bad)


def test_scan_allows_fake_user_me(tmp_path):
    # 예시 자료의 가짜 사용자 이름 me (C:\Users\me\…) 는 통과, me 로 시작하는 다른 이름은 걸림
    (tmp_path / "ok.json").write_text('{"dir": "C:' + '\\\\Users\\\\me\\\\.claude-work"}\n/c/Users' + "/me/x\n",
                                      encoding="utf-8")
    (tmp_path / "bad.txt").write_text("C:" + "\\Users\\mega\\x", encoding="utf-8")
    assert release.scan(tmp_path, ["ok.json", "bad.txt"]) == [("bad.txt", 1, "개인 경로 (…\\Users\\이름)")]


def test_scan_extra_words(tmp_path):
    (tmp_path / "a.txt").write_text("hello\nby Hong Gildong\n", encoding="utf-8")
    assert release.scan(tmp_path, ["a.txt"], ["hong gildong", ""]) == [("a.txt", 2, "개인 낱말")]


def test_repo_has_no_private_traces():
    found = release.scan(ROOT, release.repo_files())
    assert found == [], found


# ---- 판 · 저장소 주소 ----

def test_check_versions(monkeypatch):
    monkeypatch.setattr(update, "REPO", "o/r")
    assert release.check_versions("o/r", "v" + __version__) == []
    assert len(release.check_versions("o/r", "v99.0.0")) == 1
    assert len(release.check_versions("x/y", "v" + __version__)) == 1
    assert len(release.check_versions("o/r", "latest")) == 1
    monkeypatch.setattr(update, "REPO", "")
    assert any("REPO" in b for b in release.check_versions("o/r", "v" + __version__))


# ---- 펌웨어 ----

def esp_image(ver, size=4096):
    b = bytearray(size)
    b[0] = 0xE9
    struct.pack_into("<I", b, 32, 0xABCD5432)
    b[48:48 + len(ver)] = ver.encode()
    return bytes(b)


def test_firmware(tmp_path):
    src, out = tmp_path / "src", tmp_path / "out"
    src.mkdir()
    out.mkdir()
    v3, v1 = esp_image("1.2.3"), b"not an image" * 30
    (src / "hermes_v3.bin").write_bytes(v3)
    (src / "hermes_v1.bin").write_bytes(v1)
    meta = release.firmware(src, out)
    assert meta == {"v3": {"file": "hermes_v3.bin", "size": len(v3), "sha256": hashlib.sha256(v3).hexdigest(), "ver": "1.2.3"},
                    "v1": {"file": "hermes_v1.bin", "size": len(v1), "sha256": hashlib.sha256(v1).hexdigest(), "ver": ""}}
    assert json.loads((out / "firmware.json").read_text(encoding="utf-8")) == meta
    assert (out / "hermes_v3.bin").read_bytes() == v3


def test_firmware_too_big_or_missing(tmp_path):
    (tmp_path / "hermes_v3.bin").write_bytes(b"\0" * (update.FW_MAX + 1))
    with pytest.raises(ValueError):
        release.firmware(tmp_path, tmp_path)
    with pytest.raises(ValueError):
        release.firmware(tmp_path / "없음", tmp_path)


def test_main_refuses_without_repo_in_update(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(update, "REPO", "")
    assert release.main(["o/r", "v" + __version__, "--out", str(tmp_path)]) == 1
    assert not (tmp_path / "INSTALL.md").exists()


def test_main_writes(tmp_path, monkeypatch):
    monkeypatch.setattr(update, "REPO", "o/r")
    (tmp_path / "fw").mkdir()
    (tmp_path / "fw" / "hermes_v3.bin").write_bytes(esp_image("9.9"))
    assert release.main(["o/r", "v" + __version__, "--fw", str(tmp_path / "fw"), "--out", str(tmp_path / "out")]) == 0
    assert "{REPO}" not in (tmp_path / "out" / "INSTALL.md").read_text(encoding="utf-8")
    assert json.loads((tmp_path / "out" / "firmware.json").read_text(encoding="utf-8"))["v3"]["ver"] == "9.9"
