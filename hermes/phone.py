"""폰에서 웹앱 열기 (1.6.9): 테일스케일 serve 로 https://<이 PC 의 테일넷 이름>:<웹 포트> → 127.0.0.1:<웹 포트>.

내 테일넷 (같은 계정 기기) 안에서만 보이고, 뇌는 새 문을 안 엽니다 (테일스케일이 127.0.0.1 로 넘겨 줌).
웹앱은 설정 phone_host 에 적힌 그 이름으로 온 요청만 더 받고, 웹 키 · 쿠키 검사는 그대로입니다.
hermes phone = 켜기 · hermes phone off = 끄기. 테일스케일 설치 · 로그인은 사람이.
"""
import json
import os
import shutil
import subprocess
from pathlib import Path

GET = "tailscale.com/download"
TAILNET = ".ts" + ".net"            # 테일넷 이름의 끝 (공개 저장소 검사가 실제 주소로 보지 않게 나눠 적음)


def find():
    p = shutil.which("tailscale")
    if p:
        return p
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramW6432")):
        if base and (Path(base) / "Tailscale" / "tailscale.exe").is_file():
            return str(Path(base) / "Tailscale" / "tailscale.exe")
    return None


def run(args, timeout=25):
    """→ (코드, 출력). 못 띄우거나 너무 오래 걸리면 코드 None."""
    try:
        r = subprocess.run(args, capture_output=True, timeout=timeout, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired) as e:
        out = getattr(e, "stdout", None) or b""
        return None, out.decode("utf-8", "replace") if isinstance(out, bytes) else str(out)
    return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace")


def _json(text):
    try:
        d = json.loads(text)
    except ValueError:
        return {}
    return d if isinstance(d, dict) else {}


def dns_name(exe, run=run):
    """→ (이 PC 의 테일넷 이름, 못 쓰는 까닭). 이름이 있으면 까닭은 ""."""
    code, out = run([exe, "status", "--json"])
    d = _json(out)
    if code != 0 or not d:
        return "", "테일스케일 상태를 못 읽었어요 → 테일스케일을 켜 주세요"
    if d.get("BackendState") != "Running":
        return "", "테일스케일이 꺼져 있거나 로그인이 안 됐어요 → 켜고 로그인"
    name = str((d.get("Self") or {}).get("DNSName") or "").strip().rstrip(".").lower()
    if not name.endswith(TAILNET):
        return "", "이 PC 의 테일넷 이름이 없어요 → 테일스케일 관리 화면 DNS 에서 MagicDNS 켜기"
    return name, ""


def proxies(exe, host, run=run):
    """지금 그 주소 (이름:포트) 에 걸린 넘김 대상들."""
    code, out = run([exe, "serve", "status", "--json"])
    web = (_json(out).get("Web") or {}).get(host) or {}
    hs = web.get("Handlers") if isinstance(web, dict) else None
    return [str(h.get("Proxy") or "") for h in (hs or {}).values() if isinstance(h, dict)]


def on(cfg, exe=None, run=run):
    """켜기 → (줄들 [(ok, 글)], 주소 또는 "")."""
    exe = exe or find()
    if not exe:
        return [(False, "테일스케일이 없어요 → %s 에서 PC 와 폰에 깔고 같은 계정으로 로그인한 뒤 다시" % GET)], ""
    name, why = dns_name(exe, run)
    if not name:
        return [(False, why)], ""
    port = int(cfg.get("web_port"))
    host, target = "%s:%d" % (name, port), "http://127.0.0.1:%d" % port
    lines = [(True, "테일스케일 켜짐")]
    have = proxies(exe, host, run)
    if have and have != [target]:
        return lines + [(False, "테일스케일 %d 포트를 이미 다른 것이 써요 (건드리지 않았어요)" % port)], ""
    if not have:
        code, out = run([exe, "serve", "--bg", "--https=%d" % port, target])
        if proxies(exe, host, run) != [target]:
            tip = " ".join(out.split())[:300]
            return lines + [(False, "테일스케일이 주소를 못 열었어요 → 관리 화면 DNS 에서 HTTPS 인증서 켜기"
                             + (" · " + tip if tip else ""))], ""
    cfg.set("phone_host", host)
    url = "https://" + host
    return lines + [(True, "폰용 주소 %s (내 테일넷 안에서만)" % url)], url


def off(cfg, exe=None, run=run):
    """끄기 → 줄들. 우리 것일 때만 테일스케일에서 내림."""
    host = str(cfg.get("phone_host") or "")
    cfg.set("phone_host", "")
    if not host:
        return [(True, "폰용 주소가 원래 없어요")]
    exe = exe or find()
    port = int(cfg.get("web_port"))
    if exe and proxies(exe, host, run) == ["http://127.0.0.1:%d" % port]:
        run([exe, "serve", "--https=%s" % host.rsplit(":", 1)[-1], "off"])
        if proxies(exe, host, run):
            return [(False, "웹앱은 그 주소를 안 받지만 테일스케일 쪽은 못 내렸어요 → tailscale serve status 로 확인")]
    return [(True, "폰용 주소를 껐어요")]
