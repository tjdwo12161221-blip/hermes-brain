"""태그 때 쓰는 도구: 릴리스에 올릴 파일을 만들기만 함 (깃허브에 올리기 · 릴리스 만들기는 사람 허락 뒤 따로).

  python tools/release.py 주인/이름 v0.9.0 [--fw 펌웨어폴더] [--out 출력폴더]

① 저장소 파일 (추적 + 아직 안 올린 새 파일) 에 개인 정보 흔적이 있으면 실패
   (실명처럼 코드에 적을 수 없는 낱말은 환경 변수 HERMES_PRIVATE 에 ; 로 — 이 PC 에서만)
② 태그 = hermes.__version__ = pyproject 판, 주인/이름 = hermes/update.py 의 REPO 가 아니면 실패
③ INSTALL.md 의 {REPO} · {TAG} 를 채운 사본 (자리표시가 남으면 실패)
④ --fw 폴더의 hermes_v3.bin · hermes_v1.bin → firmware.json (파일 이름 · 크기 · sha256 · ver) + bin 사본
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from hermes import __version__, update  # noqa: E402

PLACE = re.compile(r"\{[A-Z_]+\}")
REPO_RE = re.compile(r"^[\w.-]+/[\w.-]+$")
# 개인 정보 흔적 (값 자체가 아니라 모양으로 — 이 파일도 공개되므로)
PRIVATE = [
    # 가짜 사용자 이름 me (예시 자료 C:\Users\me\…) 만 통과
    (r"(?:[A-Za-z]:|/[a-z]|/mnt/[a-z])[\\/]+Users[\\/]+(?!me(?:[\\/]|$))\w", "개인 경로 (…\\Users\\이름)"),
    (r"192\.168\.\d{1,3}\.\d{1,3}", "사내 주소 (192.168.…)"),
    (r"\b100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3}\b", "테일스케일 주소 (100.64/10)"),
    (r"\.ts\.net\b", "테일스케일 이름 (ts.net)"),
    (r"mgst[_]", "관제탑 토큰"),                 # [_] = 이 파일이 스스로 걸리지 않게
    (r"[\w.+-]+@(?:gmail|naver|daum|hanmail|kakao)\.(?:com|net)", "개인 메일"),
    (r"sk-ant-[\w-]{8}|ghp_\w{20}|github_pat_\w{20}", "API 토큰"),
]


def fill(text, repo, tag):
    """INSTALL.md 자리표시 채우기. 남는 자리표시가 있으면 ValueError."""
    out = text.replace("{REPO}", repo).replace("{TAG}", tag)
    left = sorted(set(PLACE.findall(out)))
    if left:
        raise ValueError("자리표시가 남았어요: %s" % " ".join(left))
    return out


def repo_files(root=ROOT):
    out = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                         capture_output=True, check=True).stdout.decode("utf-8")
    return sorted({f for f in out.split("\0") if f})


def scan(root, names, words=()):
    """개인 정보 흔적 → [(파일, 줄 번호, 무엇)]."""
    pats = [(re.compile(p), why) for p, why in PRIVATE] + [(re.compile(re.escape(w), re.I), "개인 낱말") for w in words if w]
    found = []
    for name in names:
        try:
            text = (Path(root) / name).read_bytes().decode("utf-8", "replace")
        except OSError:
            continue
        for n, line in enumerate(text.splitlines(), 1):
            found += [(name, n, why) for p, why in pats if p.search(line)]
    return found


def check_versions(repo, tag, root=ROOT):
    """판 · 저장소 주소가 맞나 → 문제 글 목록."""
    bad = []
    if not REPO_RE.match(repo):
        bad.append("주인/이름 모양이 아니에요: %s" % repo)
    if update.parse_ver(tag) is None:
        bad.append("태그 모양이 아니에요 (v0.9.0 꼴): %s" % tag)
    elif tag.lstrip("v") != __version__:
        bad.append("태그 %s ≠ hermes.__version__ %s" % (tag, __version__))
    py = tomllib.loads((Path(root) / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    if py != __version__:
        bad.append("pyproject 판 %s ≠ hermes.__version__ %s" % (py, __version__))
    if update.REPO != repo:
        bad.append("hermes/update.py 의 REPO (%r) 를 %r 로 채워야 해요 (update 가 거기서 새 판을 봄)" % (update.REPO, repo))
    return bad


def app_ver(data):
    """ESP 앱 이미지의 판 글 (앱 설명 = 머리 24 + 조각 머리 8 = 32 바이트 뒤). 이미지가 아니면 ""."""
    if len(data) < 256 or data[0] != 0xE9 or struct.unpack_from("<I", data, 32)[0] != 0xABCD5432:
        return ""
    return data[48:80].split(b"\0", 1)[0].decode("utf-8", "replace")


def firmware(fw_dir, out):
    """fw_dir 의 hermes_<칩>.bin → out 에 사본 + firmware.json. → 그 내용 (dict)."""
    meta = {}
    for chip in update.CHIPS:
        name = "hermes_%s.bin" % chip
        p = Path(fw_dir) / name
        if not p.exists():
            continue
        data = p.read_bytes()
        if not 0 < len(data) <= update.FW_MAX:
            raise ValueError("%s 크기가 앱 칸 (0x480000) 밖이에요: %d" % (name, len(data)))
        meta[chip] = {"file": name, "size": len(data), "sha256": hashlib.sha256(data).hexdigest(), "ver": app_ver(data)}
        shutil.copyfile(p, Path(out) / name)
    if not meta:
        raise ValueError("펌웨어가 없어요: %s (hermes_v3.bin · hermes_v1.bin)" % fw_dir)
    (Path(out) / "firmware.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    return meta


def main(argv=None):
    ap = argparse.ArgumentParser(description="릴리스 파일 만들기 (올리지는 않음)")
    ap.add_argument("repo")
    ap.add_argument("tag")
    ap.add_argument("--fw", help="hermes_v3.bin · hermes_v1.bin 이 있는 폴더")
    ap.add_argument("--out", help="출력 폴더 (기본: 임시 폴더 hermes-release-<태그>)")
    a = ap.parse_args(argv)
    words = (os.environ.get("HERMES_PRIVATE") or "").split(";")
    found = scan(ROOT, repo_files(), words)
    for name, n, why in found:
        print("  !!  %s:%d %s" % (name, n, why))
    bad = check_versions(a.repo, a.tag)
    for b in bad:
        print("  !!  " + b)
    if found or bad:
        return 1
    try:
        text = fill((ROOT / "INSTALL.md").read_text(encoding="utf-8"), a.repo, a.tag)
    except ValueError as e:
        print("  !!  %s" % e)
        return 1
    out = Path(a.out or Path(tempfile.gettempdir()) / ("hermes-release-" + a.tag))
    out.mkdir(parents=True, exist_ok=True)
    (out / "INSTALL.md").write_text(text, encoding="utf-8", newline="\n")
    if a.fw:
        try:
            meta = firmware(a.fw, out)
        except ValueError as e:
            print("  !!  %s" % e)
            return 1
        for chip, m in meta.items():
            print("  OK  펌웨어 %s %s (%d 바이트)" % (chip, m["ver"] or "판 모름", m["size"]))
    else:
        print("  !!  --fw 없음: 이 릴리스엔 기기 펌웨어가 안 들어감")
    print("  OK  올릴 파일: %s" % out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
