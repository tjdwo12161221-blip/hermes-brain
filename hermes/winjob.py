"""윈도우 작업 개체: 뇌가 꺼지면 (Ctrl+C · 창 닫기 · 죽음) 뇌가 띄운 claude · agy 와 그 자식도 같이 꺼지게.

hermes run 에서만 부름. 윈도우가 아니면 아무것도 안 함. 실패해도 기록만 하고 계속 (뇌는 돌아야 함).
"""
import ctypes
import logging
import os

log = logging.getLogger("hermes.winjob")
JOB_INFO_EXTENDED = 9                       # JobObjectExtendedLimitInformation
KILL_ON_JOB_CLOSE = 0x2000                  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
_job = None                                 # 핸들을 쥐고 있어야 함 (닫히는 순간 = 뇌가 꺼질 때 다 꺼짐)


class _Basic(ctypes.Structure):
    _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", ctypes.c_uint32), ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", ctypes.c_uint32),
                ("Affinity", ctypes.c_size_t), ("PriorityClass", ctypes.c_uint32), ("SchedulingClass", ctypes.c_uint32)]


class _Io(ctypes.Structure):
    _fields_ = [(n, ctypes.c_uint64) for n in ("ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                                                "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]


class _Extended(ctypes.Structure):
    _fields_ = [("BasicLimitInformation", _Basic), ("IoInfo", _Io), ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t)]


def kill_children_on_exit():
    """이 프로세스를 「닫히면 다 끄는」 작업 개체에 넣음 → 됐나 (예외는 안 던짐)."""
    global _job
    if os.name != "nt":
        return False
    try:
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateJobObjectW.restype = wintypes.HANDLE
        k32.CreateJobObjectW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR)
        k32.SetInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)
        k32.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        k32.CloseHandle.argtypes = (wintypes.HANDLE,)
        h = k32.CreateJobObjectW(None, None)
        if not h:
            raise ctypes.WinError(ctypes.get_last_error())
        info = _Extended()
        info.BasicLimitInformation.LimitFlags = KILL_ON_JOB_CLOSE
        if not (k32.SetInformationJobObject(h, JOB_INFO_EXTENDED, ctypes.byref(info), ctypes.sizeof(info))
                and k32.AssignProcessToJobObject(h, k32.GetCurrentProcess())):
            e = ctypes.WinError(ctypes.get_last_error())
            k32.CloseHandle(h)
            raise e
        _job = h
        return True
    except Exception:
        log.warning("작업 개체를 못 만듦 (뇌가 꺼질 때 자식이 남을 수 있음)", exc_info=True)
        return False
