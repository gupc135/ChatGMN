"""Give only the launched Edge app window a native icon at the monitor's DPI."""
import ctypes as ct
from ctypes import wintypes as w
from functools import lru_cache
from pathlib import Path
import time

from . import APP_NAME

ICON = Path(__file__).resolve().parent / "web" / "heyi.ico"
user = ct.WinDLL("user32", use_last_error=True)
kernel = ct.WinDLL("kernel32", use_last_error=True)
enum_callback = ct.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
user.EnumWindows.argtypes = [enum_callback, w.LPARAM]
user.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, ct.c_int]
user.GetClassNameW.argtypes = [w.HWND, w.LPWSTR, ct.c_int]
user.GetWindowThreadProcessId.argtypes = [w.HWND, ct.POINTER(w.DWORD)]
user.GetDpiForWindow.argtypes = [w.HWND]
user.LoadImageW.argtypes = [w.HINSTANCE, w.LPCWSTR, w.UINT, ct.c_int, ct.c_int, w.UINT]
user.LoadImageW.restype = w.HANDLE
user.SendMessageTimeoutW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM, w.UINT, w.UINT,
                                     ct.POINTER(ct.c_size_t)]
kernel.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
kernel.OpenProcess.restype = w.HANDLE
kernel.QueryFullProcessImageNameW.argtypes = [w.HANDLE,w.DWORD,w.LPWSTR,ct.POINTER(w.DWORD)]
kernel.CloseHandle.argtypes = [w.HANDLE]


def windows():
    found = set()

    @enum_callback
    def collect(hwnd, unused):
        found.add(hwnd)
        return True

    user.EnumWindows(collect, 0)
    return found


def is_room(hwnd, edge):
    buf = ct.create_unicode_buffer(1024)
    user.GetClassNameW(hwnd, buf, len(buf))
    if buf.value != "Chrome_WidgetWin_1":
        return False
    user.GetWindowTextW(hwnd, buf, len(buf))
    if not buf.value.endswith(" · " + APP_NAME):
        return False
    pid = w.DWORD()
    user.GetWindowThreadProcessId(hwnd, ct.byref(pid))
    proc = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not proc:
        return False
    try:
        size = w.DWORD(len(buf))
        return bool(kernel.QueryFullProcessImageNameW(proc, 0, buf, ct.byref(size))) and Path(buf.value)==edge
    finally:
        kernel.CloseHandle(proc)


@lru_cache(maxsize=None)
def icon(size):
    # Keep handles alive for the server's lifetime. Edge owns its previous icons.
    handle = user.LoadImageW(None, str(ICON), 1, size, size, 0x10)  # IMAGE_ICON, LR_LOADFROMFILE
    if not handle:
        raise ct.WinError(ct.get_last_error())
    return handle


def apply(hwnd):
    dpi = user.GetDpiForWindow(hwnd) or 96
    for kind, logical in enumerate((16, 32)):
        handle = icon(round(logical*dpi/96))
        previous = ct.c_size_t()
        if not user.SendMessageTimeoutW(hwnd, 0x80, kind, handle, 2, 750, ct.byref(previous)):
            raise ct.WinError(ct.get_last_error())


def on_launch(existing, edge):
    # Edge can replace its window icon asynchronously once the favicon is decoded.
    try:
        for _ in range(60):
            time.sleep(.2)
            for hwnd in windows()-existing:
                if is_room(hwnd, edge):
                    apply(hwnd)
                    time.sleep(1.5)
                    if is_room(hwnd, edge):
                        apply(hwnd)
                    return
    except OSError:
        # If the window disappears, the web favicon is still available.
        return
