"""흉내 설치 시험: 이 PC 에서 INSTALL.md 를 새 사용자처럼 돌려 봄. 화면 · 재부팅 · 내려받기 없음.

  python tools/install_sim.py [--python 3.12]

- 임시 폴더를 새 집으로 (USERPROFILE · HOME · APPDATA · LOCALAPPDATA · TEMP), PATH = System32 · WindowsPowerShell 만.
- 127.0.0.1 빈 포트에 작은 서버: uv zip (이 PC 의 uv.exe 를 묶음) · 저장소 묶음 (작업 폴더 파일) · 가짜 릴리스 JSON ·
  firmware.json · 가짜 bin. 묶음 안 hermes/update.py 의 REPO · API · WEB · 주소 검사만 시험용으로 바꿈.
- INSTALL.md 블록을 주소 · sha256 만 바꿔 PowerShell 로. 3 단계 (setup = 시작 폴더 · 방화벽) 대신 hermes doctor,
  4 단계 (open = 창) · 업데이트 · 지우기 블록은 건너뜀.
- 파이썬 · 패키지 = 이 PC 의 uv 파이썬 폴더 · uv 캐시 + 오프라인. 캐시에 없으면 받지 않고 멈춤 (--python 으로 다른 판 시험).
  uv 는 오프라인이면 http 주소를 안 받아서 저장소 묶음만 같은 파일의 file:// 주소로 넘김.
- 가짜 새 태그로 update (스스로 바꾸기 + 펌웨어 받기). 뇌 다시 켜기는 끔 (새 집엔 시작 바로 가기도 없음).
- 이 PC 의 uv = 환경 변수 HERMES_SIM_UV → PATH → %USERPROFILE%\\.local\\bin\\uv.exe.
"""
import argparse
import functools
import hashlib
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))
import release  # noqa: E402

from hermes import __version__  # noqa: E402

REPO = "sim/hermes-brain"
TAG0 = "v" + __version__
TAG1 = "v" + re.sub(r"\d+$", lambda m: str(int(m.group()) + 1), __version__)     # 가짜 새 태그
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
KEEP = ("SystemRoot", "windir", "SystemDrive", "ComSpec", "PATHEXT", "OS", "PROCESSOR_ARCHITECTURE",
        "PROCESSOR_IDENTIFIER", "NUMBER_OF_PROCESSORS", "USERNAME", "USERDOMAIN", "COMPUTERNAME", "ProgramData",
        "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432", "CommonProgramFiles", "ALLUSERSPROFILE", "PUBLIC")
results = []


def say(ok, text):
    results.append((ok, text))
    print(("  OK  " if ok else "  !!  ") + text, flush=True)


def dec(b):
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return b.decode("mbcs", "replace")


def call(args, env=None, timeout=600):
    p = subprocess.run([str(a) for a in args], env=env, capture_output=True, timeout=timeout,
                       stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
    return p.returncode, dec(p.stdout) + dec(p.stderr)


def tail(text, n=15):
    return "\n        ".join(text.strip().splitlines()[-n:])


def real_uv():
    for c in (os.environ.get("HERMES_SIM_UV"), shutil.which("uv"), Path.home() / ".local" / "bin" / "uv.exe"):
        if c and Path(c).exists():
            return str(c)
    return None


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def repo_zip(dst, tag, patches):
    """작업 폴더 파일 (git 추적 + 아직 안 올린 새 파일, .venv · __pycache__ 빼고) → hermes-brain-<판>/ 아래.
    patches = {파일: [(옛 글, 새 글)]} — 옛 글이 없으면 멈춤."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as z:
        for name in release.repo_files(ROOT):
            parts = name.split("/")
            if ".venv" in parts or "__pycache__" in parts or not (ROOT / name).is_file():
                continue
            data = (ROOT / name).read_bytes()
            for old, new in patches.get(name, []):
                if old.encode() not in data:
                    raise SystemExit("바꿀 글이 없어요: %s %r" % (name, old))
                data = data.replace(old.encode(), new.encode(), 1)
            z.writestr("hermes-brain-%s/%s" % (tag.lstrip("v"), name), data)


def blocks(text):
    """INSTALL.md → [(## 제목, powershell 블록)]."""
    out, title = [], ""
    for part in re.split(r"^(## .*)$", text, flags=re.M):
        if part.startswith("## "):
            title = part[3:].strip()
        else:
            out += [(title, c) for c in re.findall(r"```powershell\n(.*?)```", part, re.S)]
    return out


def make_env(home, uv_python, uv_cache):
    s32 = Path(os.environ["SystemRoot"]) / "System32"
    roam, local = home / "AppData" / "Roaming", home / "AppData" / "Local"
    env = {k: os.environ[k] for k in KEEP if k in os.environ}
    env.update(USERPROFILE=str(home), HOME=str(home), HOMEDRIVE=home.drive, HOMEPATH=str(home)[len(home.drive):],
               APPDATA=str(roam), LOCALAPPDATA=str(local), TEMP=str(local / "Temp"), TMP=str(local / "Temp"),
               PATH="%s;%s" % (s32, s32 / "WindowsPowerShell" / "v1.0"),
               UV_PYTHON_INSTALL_DIR=uv_python, UV_CACHE_DIR=uv_cache, UV_OFFLINE="1", UV_PYTHON_DOWNLOADS="never",
               UV_TOOL_DIR=str(roam / "uv" / "tools"), UV_PYTHON_BIN_DIR=str(home / ".local" / "bin"),
               UV_NO_CONFIG="1", UV_NO_PROGRESS="1")
    for d in (roam, local / "Temp"):
        d.mkdir(parents=True, exist_ok=True)
    return env


def ps(code, env, home):
    f = home / "AppData" / "Local" / "Temp" / "block.ps1"
    f.write_text(code, encoding="utf-8-sig")
    return call([Path(os.environ["SystemRoot"]) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe",
                 "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", f], env)


def alive(pid):
    return ('"%d"' % pid) in call(["tasklist", "/FI", "PID eq %d" % pid, "/NH", "/FO", "CSV"])[1]


def pyrun(tool, code, env):
    return call([tool / "Scripts" / "python.exe", "-I", "-c", code], env, timeout=300)


def sim(tmp, uv, uv_python, uv_cache, py, state):
    home, www = tmp / "home", tmp / "www"
    www.mkdir()
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(www)))
    state["srv"] = srv
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d" % srv.server_address[1]

    # 서버에 올릴 것
    text = release.fill((ROOT / "INSTALL.md").read_text(encoding="utf-8"), REPO, TAG0)
    m = re.search(r"https://github\.com/(\S+/uv-x86_64-pc-windows-msvc\.zip)", text)
    uvzip = www / m.group(1)
    uvzip.parent.mkdir(parents=True)
    with zipfile.ZipFile(uvzip, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(uv, "uv.exe")
    sha = hashlib.sha256(uvzip.read_bytes()).hexdigest()
    cur = re.search(r'^REPO = "[^"]*"', (ROOT / "hermes" / "update.py").read_text(encoding="utf-8"), re.M).group(0)
    upd = [(cur, 'REPO = "%s"' % REPO), ('API = "https://api.github.com"', 'API = "%s"' % base),
           ('WEB = "https://github.com"', 'WEB = "%s"' % www.as_uri()),
           # 시험 묶음만: 주소 검사를 이 PC 의 시험 서버 (127.0.0.1 http) · 시험 폴더 (file://) 로 넓힘
           ('return u.scheme == "https" and u.hostname in HOSTS and u.port in (None, 443)',
            'return (u.scheme, u.hostname) in (("http", "127.0.0.1"), ("file", None)) or u.hostname in HOSTS')]
    tags = www / REPO / "archive" / "refs" / "tags"
    repo_zip(tags / (TAG0 + ".zip"), TAG0, {"hermes/update.py": upd})
    v1 = TAG1.lstrip("v")
    repo_zip(tags / (TAG1 + ".zip"), TAG1, {
        "hermes/update.py": upd, "hermes/__init__.py": [('"%s"' % __version__, '"%s"' % v1)],
        "pyproject.toml": [('version = "%s"' % __version__, 'version = "%s"' % v1)]})
    fw_src, dl = tmp / "fw_src", www / REPO / "releases" / "download" / TAG1
    fw_src.mkdir()
    dl.mkdir(parents=True)
    bins = {"v3": os.urandom(8192), "v1": os.urandom(4096)}
    for c, b in bins.items():
        (fw_src / ("hermes_%s.bin" % c)).write_bytes(b)
    release.firmware(fw_src, dl)
    rel = www / "repos" / REPO / "releases" / "latest"
    rel.parent.mkdir(parents=True)
    rel.write_text(json.dumps({"tag_name": TAG1, "assets": [
        {"name": n, "browser_download_url": "%s/%s/releases/download/%s/%s" % (base, REPO, TAG1, n)}
        for n in ("firmware.json", "hermes_v3.bin", "hermes_v1.bin")]}), encoding="utf-8")

    # INSTALL.md 를 이 서버로
    text = text.replace("https://github.com/%s/archive/" % REPO, "%s/%s/archive/" % (www.as_uri(), REPO))
    text = text.replace("https://github.com/", base + "/")
    text, n = re.subn(r"'[0-9a-f]{64}'", "'%s'" % sha, text)
    assert n == 1, "INSTALL.md 의 sha256 자리가 %d 개" % n
    if py:
        assert "--python 3.13" in text
        text = text.replace("--python 3.13", "--python " + py)
        say(True, "파이썬 %s 로 시험 (INSTALL.md 는 3.13)" % py)
    env = make_env(home, uv_python, uv_cache)
    hermes = home / "hermes-brain" / "bin" / "hermes.exe"
    tool = home / "AppData" / "Roaming" / "uv" / "tools" / "hermes-brain"

    for title, code in blocks(text):
        step = title[:1]
        if step == "3":
            assert "hermes.exe') setup" in code
            code = "& (Join-Path $env:USERPROFILE 'hermes-brain\\bin\\hermes.exe') doctor"
        elif step == "4":
            say(True, "4 단계 (hermes open) 건너뜀: 창을 띄움")
            continue
        elif step not in "012" or not step:
            continue
        t0 = time.time()
        rc, out = ps(code, env, home)
        if step == "3":
            n = len(re.findall(r"^  (OK|!!)  ", out, re.M))
            say(n > 0, "setup 대신 hermes doctor: %d 줄 (!! %d 줄 — 새 집이라 AI · 기기 없음은 정상)\n        %s"
                % (n, out.count("  !!  "), tail(out, 20)))
            continue
        if rc != 0:
            say(False, "%s: 실패 (%d)\n        %s" % (title, rc, tail(out)))
            if "network" in out.lower() and "disabled" in out.lower():
                say(False, "uv 캐시에 없는 패키지가 있어 멈춤 (내려받지 않음). 다른 파이썬 판으로: --python 3.12")
            return
        say(True, "%s (%.0f 초)" % (title, time.time() - t0))

    say(hermes.exists(), "hermes.exe 생김")
    say((tool / "uv-receipt.toml").exists() and (tool / "Scripts" / "pythonw.exe").exists(), "도구 가상 환경 · pythonw.exe")
    web = sorted(p.name for p in (ROOT / "hermes" / "web").glob("*") if p.is_file())
    rc, out = pyrun(tool, "import sys, tkinter, pathlib, hermes; tkinter.Tcl(); w = pathlib.Path(hermes.__file__).parent / 'web'; "
                          "print(sys.version.split()[0], hermes.__version__, ','.join(sorted(p.name for p in w.glob('*'))))", env)
    say(rc == 0, "tkinter · 판: %s" % out.strip())
    if web:
        say(rc == 0 and out.split()[-1] == ",".join(web), "웹앱 파일 (hermes/web) 이 패키지에 들어감")
    got = set(out.split()[-1].split(",")) if rc == 0 and out.split() else set()
    miss = [n for n in ("device.html", "device.js", "device.css") if n not in got]     # 4 차 가상 기기 화면
    say(not miss, "가상 기기 화면 (web/device.*) 이 패키지에 들어감" + (" (없음: %s)" % ", ".join(miss) if miss else ""))

    # 가짜 뇌: 도구 가상 환경 pythonw 로 brain.pid 만 쓰고 잠 (진짜 뇌는 기기 포트를 써서 안 띄움). update 가 꺼야 파일이 풀림
    fake = subprocess.Popen([tool / "Scripts" / "pythonw.exe", "-I", "-c",
                             "from hermes import update; update.write_pid(); import time; time.sleep(300)"],
                            env=env, creationflags=NO_WINDOW)
    state["pids"] = [fake.pid]
    pidf = home / "hermes-brain" / "brain.pid"
    end = time.time() + 20
    while time.time() < end and not pidf.exists():
        time.sleep(0.2)
    brain = json.loads(pidf.read_text(encoding="utf-8"))["pid"] if pidf.exists() else None
    state["pids"].append(brain)
    say(bool(brain) and alive(brain), "가짜 뇌 켬 (brain.pid %s)" % brain)

    # update: 가짜 새 태그로 스스로 바꾸기 + 펌웨어
    rc, out = call([hermes, "update"], env, timeout=120)
    if rc == 2 and "hermes setup" in out:
        say(False, "cli 에 update 가 아직 없음 (조율자 합친 뒤 다시) → update.run 직접")
        rc, out = pyrun(tool, "from hermes import update\nfor ok, t in update.run(restart=False): print(('OK ' if ok else '!! ') + t)", env)
    say(rc == 0 and "!!" not in out, "update 시작: %s" % out.strip())
    log = home / "hermes-brain" / "update.log"
    end = time.time() + 300
    while time.time() < end and not (log.exists() and "done" in log.read_text(encoding="utf-8-sig", errors="replace")):
        time.sleep(1)
    got = log.read_text(encoding="utf-8-sig", errors="replace") if log.exists() else ""
    m = re.search(r"start pid (\d+)", got)
    state["pid"] = int(m.group(1)) if m else None
    say("install ok" in got, "update 스크립트: uv tool install --force\n        %s" % tail(got, 40))
    rc, out = pyrun(tool, "import hermes; print(hermes.__version__)", env)
    say(out.strip() == v1, "바뀐 판: %s (기대 %s)" % (out.strip(), v1))
    say(fake.poll() is not None and brain and not alive(brain), "update 가 돌던 뇌 (가짜) 를 끄고 바꿈")
    left = list((home / "AppData" / "Local" / "Temp").glob("hermes-update-*.ps1"))
    say(not left and "done" in got, "스크립트가 스스로 지워짐")
    if "fw-fetch exit 0" not in got:
        say(False, "hermes fw-fetch 가 안 됨 (cli 에 아직 없으면 조율자 합친 뒤 다시) → update.fw_fetch 직접")
        rc, out = pyrun(tool, "from hermes import update\nfor ok, t in update.fw_fetch(): print(('OK ' if ok else '!! ') + t)", env)
    fw = home / "hermes-brain" / "fw"
    same = all((fw / ("hermes_%s.bin" % c)).exists() and (fw / ("hermes_%s.bin" % c)).read_bytes() == b for c, b in bins.items())
    say(same, "펌웨어 받음 (sha256 · 크기 확인): %s" % (", ".join(sorted(p.name for p in fw.glob("*"))) if fw.exists() else "없음"))


def main(argv=None):
    sys.stdout.reconfigure(errors="replace")             # 윈도우 콘솔 (cp949) 에 없는 글자가 doctor 줄에 있을 수 있음
    ap = argparse.ArgumentParser(description="흉내 설치 시험 (화면 · 재부팅 · 내려받기 없음)")
    ap.add_argument("--python", help="INSTALL.md 의 --python 3.13 대신 쓸 판 (캐시에 3.13 패키지가 없을 때)")
    a = ap.parse_args(argv)
    uv = real_uv()
    if not uv:
        print("이 PC 의 uv 를 못 찾았어요 (HERMES_SIM_UV 로 알려 주세요)")
        return 2
    uv_python = call([uv, "python", "dir"])[1].strip()
    uv_cache = call([uv, "cache", "dir"])[1].strip()
    tmp = Path(tempfile.mkdtemp(prefix="hermes-sim-"))
    state = {}
    try:
        sim(tmp, uv, uv_python, uv_cache, a.python, state)
    finally:
        if state.get("srv"):
            state["srv"].shutdown()
            state["srv"].server_close()
        for pid in [state.get("pid")] + state.get("pids", []):   # 띄운 것만 번호로
            if pid and alive(pid):
                call(["taskkill", "/F", "/PID", str(pid)])
                say(False, "안 끝난 프로세스를 꺼 버림 (PID %d)" % pid)

        def unlock(fn, p, _):                           # 읽기 전용 파일
            os.chmod(p, 0o700)
            fn(p)
        for _ in range(5):
            try:
                shutil.rmtree(tmp, onerror=unlock)
            except OSError:
                time.sleep(2)
            if not tmp.exists():
                break
        say(not tmp.exists(), "임시 폴더 지움")
    bad = [t for ok, t in results if not ok]
    print("\n%d 개 중 %d 개 OK" % (len(results), len(results) - len(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
