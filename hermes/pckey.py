"""발표 리모컨 (1.4.25): 기기 → 이 PC 맨 앞 창에 쪽 넘기기 키 하나.

다음 = PageDown · 이전 = PageUp (시판 발표 리모컨과 같은 키 — 파워포인트 쇼 · PDF 뷰어 · 구글 슬라이드가 받음).
그 밖의 키는 안 보냄. PC 가 잠겨 있으면 (맨 앞 창 없음) 오류. 윈도우만.

POST /api/pc/key {"key": "next" | "prev"} → {"ok", "app": 맨 앞 창 이름 (40 자), "error"}
"""
import ctypes
import sys

KEYS = {"next": 0x22, "prev": 0x21}             # VK_NEXT (PageDown) · VK_PRIOR (PageUp)
APP_N = 40
KEYEVENTF_KEYUP, KEYEVENTF_EXTENDEDKEY, INPUT_KEYBOARD = 0x2, 0x1, 1


class _KI(ctypes.Structure):
    _fields_ = [("wVk", ctypes.c_ushort), ("wScan", ctypes.c_ushort), ("dwFlags", ctypes.c_ulong),
                ("time", ctypes.c_ulong), ("dwExtraInfo", ctypes.c_size_t)]


class _IN(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("ki", _KI), ("pad", ctypes.c_byte * 32)]   # 마우스 입력 크기만큼 (공용체 크기 맞춤)
    _anonymous_ = ("u",)
    _fields_ = [("type", ctypes.c_ulong), ("u", _U)]


def _title(u32, hwnd):
    buf = ctypes.create_unicode_buffer(256)
    u32.GetWindowTextW(hwnd, buf, 256)
    t = " ".join(buf.value.split())
    return t if len(t) <= APP_N else t[:APP_N - 1] + "…"


def press(key):
    """(오류 글 또는 None, 맨 앞 창 이름)."""
    vk = KEYS.get(key)
    if vk is None:
        return "next · prev 만 돼요", ""
    if sys.platform != "win32":
        return "윈도우 PC 에서만 돼요", ""
    u32 = ctypes.WinDLL("user32", use_last_error=True)
    u32.GetForegroundWindow.restype = ctypes.c_void_p
    hwnd = u32.GetForegroundWindow()
    if not hwnd:
        return "PC 화면이 잠겨 있거나 앞 창이 없어요", ""
    app = _title(u32, ctypes.c_void_p(hwnd))
    ins = (_IN * 2)()
    for i, up in enumerate((0, KEYEVENTF_KEYUP)):
        ins[i].type = INPUT_KEYBOARD
        ins[i].ki = _KI(vk, 0, KEYEVENTF_EXTENDEDKEY | up, 0, 0)
    sent = u32.SendInput(2, ins, ctypes.sizeof(_IN))
    if sent != 2:
        return "PC 가 키를 안 받았어요 (관리자 창이면 안 돼요)", app
    return None, app
