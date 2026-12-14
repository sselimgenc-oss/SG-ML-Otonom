"""Capraz platform (Linux/POSIX + Windows) dosya kilidi, disk alani ve tepe bellek yardimcilari.

Saf Python stdlib (harici bagimlilik yok; numpy/pandas/pyarrow/requests ice aktarmaz).
- POSIX: `fcntl.flock` ve `os.statvfs` / `resource` davranisini birebir korur.
- Windows: Win32 `LockFileEx` / `UnlockFileEx` (paylasimli + dislayici + bloklamasiz,
  0 baytlik dosyada ve dosya imlecinden bagimsiz guvenli kilit), `shutil.disk_usage` ve
  `GetProcessMemoryInfo` (PeakWorkingSetSize) kullanir.
"""
from __future__ import annotations

import os
import shutil
import sys
from typing import IO, Any

if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes
    import msvcrt

    LOCK_SH = 1
    LOCK_EX = 2
    LOCK_NB = 4
    LOCK_UN = 8

    _LOCKFILE_FAIL_IMMEDIATELY = 0x00000001
    _LOCKFILE_EXCLUSIVE_LOCK = 0x00000002
    _ERROR_LOCK_VIOLATION = 33
    _ERROR_IO_PENDING = 997

    class _OVERLAPPED(ctypes.Structure):
        _fields_ = [
            ("Internal", ctypes.c_void_p),
            ("InternalHigh", ctypes.c_void_p),
            ("Offset", wintypes.DWORD),
            ("OffsetHigh", wintypes.DWORD),
            ("hEvent", wintypes.HANDLE),
        ]

    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel32.LockFileEx.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.POINTER(_OVERLAPPED),
    ]
    _kernel32.LockFileEx.restype = wintypes.BOOL
    _kernel32.UnlockFileEx.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.POINTER(_OVERLAPPED),
    ]
    _kernel32.UnlockFileEx.restype = wintypes.BOOL

    def _to_fd(fd_or_file: int | IO[Any]) -> int:
        return fd_or_file if isinstance(fd_or_file, int) else fd_or_file.fileno()

    def flock(fd_or_file: int | IO[Any], flags: int) -> None:
        """POSIX `fcntl.flock` esdegeri Win32 byte-araligi dosya kilidi ([0, 1])."""
        fd = _to_fd(fd_or_file)
        handle = msvcrt.get_osfhandle(fd)
        ov = _OVERLAPPED()
        ov.Offset = 0
        ov.OffsetHigh = 0
        ov.hEvent = None

        if flags & LOCK_UN:
            ok = _kernel32.UnlockFileEx(handle, 0, 1, 0, ctypes.byref(ov))
            if not ok:
                err = ctypes.get_last_error()
                # Kilit zaten serbestse (ERROR_NOT_LOCKED=158) POSIX flock(LOCK_UN) gibi sessizce gec
                if err != 158:
                    raise ctypes.WinError(err)
            return

        win_flags = 0
        if flags & LOCK_EX:
            win_flags |= _LOCKFILE_EXCLUSIVE_LOCK
        if flags & LOCK_NB:
            win_flags |= _LOCKFILE_FAIL_IMMEDIATELY

        ok = _kernel32.LockFileEx(handle, win_flags, 0, 1, 0, ctypes.byref(ov))
        if not ok:
            err = ctypes.get_last_error()
            if (flags & LOCK_NB) and err in (_ERROR_LOCK_VIOLATION, _ERROR_IO_PENDING):
                raise BlockingIOError(err, "dosya baska surec veya tanimlayici tarafindan kilitli")
            raise ctypes.WinError(err)

    class _PROCESS_MEMORY_COUNTERS(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t),
            ("PeakPagefileUsage", ctypes.c_size_t),
        ]

    def peak_rss_kb() -> int:
        """Surecin tepe bellek kullanimi (KiB) — Windows GetProcessMemoryInfo."""
        psapi = ctypes.WinDLL("psapi", use_last_error=True)
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        psapi.GetProcessMemoryInfo.argtypes = [
            wintypes.HANDLE,
            ctypes.POINTER(_PROCESS_MEMORY_COUNTERS),
            wintypes.DWORD,
        ]
        psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
        pmc = _PROCESS_MEMORY_COUNTERS()
        pmc.cb = ctypes.sizeof(pmc)
        if not psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
            return 0
        return int(pmc.PeakWorkingSetSize // 1024)

else:
    import fcntl as _fcntl
    import resource as _resource

    LOCK_SH = _fcntl.LOCK_SH
    LOCK_EX = _fcntl.LOCK_EX
    LOCK_NB = _fcntl.LOCK_NB
    LOCK_UN = _fcntl.LOCK_UN

    def flock(fd_or_file: int | IO[Any], flags: int) -> None:
        _fcntl.flock(fd_or_file, flags)

    def peak_rss_kb() -> int:
        """Surecin tepe bellek kullanimi (KiB) — Linux VmHWM veya ru_maxrss."""
        try:
            with open("/proc/self/status", encoding="ascii") as fh:
                for line in fh:
                    if line.startswith("VmHWM:"):
                        return int(line.split()[1])
        except OSError:
            pass
        val = int(_resource.getrusage(_resource.RUSAGE_SELF).ru_maxrss)
        return val // 1024 if sys.platform == "darwin" else val


def peak_rss_mib() -> float:
    return peak_rss_kb() / 1024.0


def safe_fchmod(fd: int, mode: int) -> None:
    """POSIX'te `os.fchmod` uygular; Windows'ta guvenli no-op."""
    fn = getattr(os, "fchmod", None)
    if fn is not None:
        fn(fd, mode)


def disk_usage_bytes(path: str) -> tuple[int, int]:
    """(free_bytes, total_bytes). POSIX'te (veya test monkeypatch'inde) `os.statvfs`, Windows'ta `shutil.disk_usage`."""
    statvfs_fn = getattr(os, "statvfs", None)
    if statvfs_fn is not None:
        st = statvfs_fn(path)
        return int(st.f_bavail * st.f_frsize), int(st.f_blocks * st.f_frsize)
    du = shutil.disk_usage(path)
    return int(du.free), int(du.total)


def disk_free_bytes(path: str) -> int:
    """Bos disk alani (bayt). `f_blocks` gerektirmez (yalniz `f_bavail * f_frsize`)."""
    statvfs_fn = getattr(os, "statvfs", None)
    if statvfs_fn is not None:
        st = statvfs_fn(path)
        return int(st.f_bavail * st.f_frsize)
    return int(shutil.disk_usage(path).free)


def system_meminfo_bytes() -> dict[str, int]:
    """MemTotal/MemAvailable/SwapTotal/SwapFree (bayt). Linux: /proc/meminfo, Windows: GlobalMemoryStatusEx."""
    if sys.platform == "win32":
        class _MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", wintypes.DWORD),
                ("dwMemoryLoad", wintypes.DWORD),
                ("ullTotalPhys", ctypes.c_uint64),
                ("ullAvailPhys", ctypes.c_uint64),
                ("ullTotalPageFile", ctypes.c_uint64),
                ("ullAvailPageFile", ctypes.c_uint64),
                ("ullTotalVirtual", ctypes.c_uint64),
                ("ullAvailVirtual", ctypes.c_uint64),
                ("ullAvailExtendedVirtual", ctypes.c_uint64),
            ]

        ms = _MEMORYSTATUSEX()
        ms.dwLength = ctypes.sizeof(ms)
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.GlobalMemoryStatusEx.argtypes = [ctypes.POINTER(_MEMORYSTATUSEX)]
        k32.GlobalMemoryStatusEx.restype = wintypes.BOOL
        if not k32.GlobalMemoryStatusEx(ctypes.byref(ms)):
            raise OSError("GlobalMemoryStatusEx failed")
        sw_tot = max(0, int(ms.ullTotalPageFile) - int(ms.ullTotalPhys))
        sw_free = max(0, min(sw_tot, int(ms.ullAvailPageFile) - int(ms.ullAvailPhys)))
        return {
            "MemTotal": int(ms.ullTotalPhys),
            "MemAvailable": int(ms.ullAvailPhys),
            "SwapTotal": sw_tot,
            "SwapFree": sw_free,
        }
    out: dict[str, int] = {}
    with open("/proc/meminfo", encoding="ascii") as f:
        for line in f:
            k, _, v = line.partition(":")
            if k in ("MemTotal", "MemAvailable", "SwapTotal", "SwapFree"):
                out[k] = int(v.split()[0]) * 1024
    return out
