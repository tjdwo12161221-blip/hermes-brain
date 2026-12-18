"""mDNS: 사내망에 「여기 Hermes 뇌가 있어요」 를 알림 (PC 주소가 바뀌어도 기기가 찾게).

서비스 _hermes._tcp.local. · 속성 v=1 · fp=<인증서 지문>.
"""
import re
import socket

from zeroconf import ServiceInfo, Zeroconf

SERVICE = "_hermes._tcp.local."


def host_name() -> str:
    """"hermes-" + 컴퓨터 이름 (소문자 a-z 0-9 - 만), 40 자. 끝의 - 는 뗌."""
    n = re.sub(r"[^a-z0-9-]", "", socket.gethostname().lower())
    return ("hermes-" + n)[:40].rstrip("-")


def advertise(name, ip, port, fp, zc_cls=Zeroconf):
    """알리기 시작 → 손잡이 (끌 때 stop)."""
    info = ServiceInfo(SERVICE, f"{name}.{SERVICE}", addresses=[socket.inet_aton(ip)], port=port,
                       properties={"v": "1", "fp": fp}, server=f"{name}.local.")
    zc = zc_cls(interfaces=[ip])
    try:
        zc.register_service(info)
    except Exception:
        zc.close()
        raise
    return zc, info


def stop(handle) -> None:
    zc, info = handle
    try:
        zc.unregister_service(info)
    finally:
        zc.close()
