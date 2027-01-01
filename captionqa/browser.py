"""Notices when the browser that shows the page is closed. Closing only the tab doesn't count.

Windows only: it finds the program behind the page's connection and watches whether that program
still has a window. Some browsers keep running without a window, so the program alone says too little."""
import ctypes
import os
import sys
import threading
import time
from ctypes import wintypes

GRACE = 15          # seconds to come back, for example when a browser restarts for an update
LIVE = 90           # a page in a hidden tab may ask for news only once a minute


class Watch:
    """`visit` is called for every request of the page, `closed` once its browser is gone. `known` is the
    browser of the last run, and `changed` is called to remember a new one."""

    def __init__(self, closed, known=None, changed=None):
        self.closed, self.changed = closed, changed
        self.lock = threading.Lock()
        self.seen = {}               # (process id, start time) -> when its page last asked for something
        self.last = None             # the browser used most recently: the one that matters
        self.gone_since = None
        if sys.platform != "win32":
            return
        if known:
            self.last = tuple(known)
            self.seen[self.last] = time.time()
            if not _open(self.last):      # closed while this app wasn't running
                self._finish()
        threading.Thread(target=self._watch, daemon=True).start()

    def visit(self, client_port, server_port):
        if sys.platform != "win32":
            return
        try:
            b = _browser(_owner(client_port, server_port))
        except OSError:
            return
        if b:
            with self.lock:
                new, self.last = b != self.last, b
                self.seen[b] = time.time()
                self.gone_since = None
            if new and self.changed:
                self.changed(b)

    def _watch(self):
        while True:
            time.sleep(2)
            try:
                self._look()
            except Exception as e:          # never let this stop the app
                print(f"The browser could not be watched ({type(e).__name__}: {e})", flush=True)
                time.sleep(60)

    def _look(self):
        last, now = self.last, time.time()
        if not last:
            return
        # Another browser keeps the list only while the page is open in it.
        if _open(last) or any(b != last and now - t < LIVE and _open(b) for b, t in list(self.seen.items())):
            self.gone_since = None
            return
        self.gone_since = self.gone_since or now
        if now - self.gone_since >= GRACE and self.last == last:
            self._finish()

    def _finish(self):
        if self.closed():                 # False while clips are still being checked: try again later
            with self.lock:
                self.seen.pop(self.last, None)
                self.last = self.gone_since = None
            if self.changed:
                self.changed(None)


if sys.platform == "win32":
    _k, _u = ctypes.WinDLL("kernel32", use_last_error=True), ctypes.WinDLL("user32", use_last_error=True)
    _ip = ctypes.WinDLL("iphlpapi")
    _k.OpenProcess.restype = _k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    _k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _k.CloseHandle.argtypes = [wintypes.HANDLE]
    _CALL = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    class _Row(ctypes.Structure):
        _fields_ = [(n, wintypes.DWORD) for n in ("state", "addr", "port", "raddr", "rport", "pid")]

    class _Proc(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD),
                    ("heap", ctypes.c_size_t), ("module", wintypes.DWORD), ("threads", wintypes.DWORD),
                    ("parent", wintypes.DWORD), ("prio", wintypes.LONG), ("flags", wintypes.DWORD),
                    ("exe", wintypes.WCHAR * 260)]
    _k.Process32FirstW.argtypes = _k.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_Proc)]


def _owner(client_port, server_port):
    """The process at the other end of a connection to this computer's own server."""
    size = wintypes.DWORD(0)
    _ip.GetExtendedTcpTable(None, ctypes.byref(size), False, 2, 5, 0)
    for _ in range(3):
        buf = ctypes.create_string_buffer(size.value + 4096)
        size = wintypes.DWORD(len(buf))
        if _ip.GetExtendedTcpTable(buf, ctypes.byref(size), False, 2, 5, 0) == 0:
            break
    else:
        return 0
    n = wintypes.DWORD.from_buffer(buf).value

    def port(x):
        return (x & 0xFF) << 8 | (x >> 8) & 0xFF
    for r in (_Row * n).from_buffer(buf, 4):
        if port(r.port) == client_port and port(r.rport) == server_port:
            return r.pid
    return 0


def _processes():
    snap = _k.CreateToolhelp32Snapshot(2, 0)
    if snap in (None, wintypes.HANDLE(-1).value):
        return {}
    out, p = {}, _Proc()
    p.size = ctypes.sizeof(_Proc)
    ok = _k.Process32FirstW(snap, ctypes.byref(p))
    while ok:
        out[p.pid] = (p.parent, p.exe.lower())
        ok = _k.Process32NextW(snap, ctypes.byref(p))
    _k.CloseHandle(snap)
    return out


def _started(pid):
    h = _k.OpenProcess(0x1000, False, pid)
    if not h:
        return 0
    t = [wintypes.FILETIME() for _ in range(4)]
    ok = _k.GetProcessTimes(wintypes.HANDLE(h), *(ctypes.byref(x) for x in t))
    _k.CloseHandle(h)
    return (t[0].dwHighDateTime << 32 | t[0].dwLowDateTime) if ok else 0


def _with_windows():
    """Processes that have a window on screen, minimised ones included."""
    out = set()

    def each(h, _):
        if _u.IsWindowVisible(h) and _u.GetWindowTextLengthW(h):
            pid = wintypes.DWORD()
            _u.GetWindowThreadProcessId(h, ctypes.byref(pid))
            out.add(pid.value)
        return True
    _u.EnumWindows(_CALL(each), 0)
    return out


def _open(browser):
    """Is this browser still running, with a window?"""
    return browser[0] in _with_windows() and _started(browser[0]) == browser[1]


def _browser(pid):
    """(process id, start time) of the browser's main process: the one that owns its windows."""
    if not pid or pid == os.getpid():
        return None
    all_, windows = _processes(), _with_windows()
    exe = all_.get(pid, (0, ""))[1]
    for _ in range(6):
        if pid in windows:
            return pid, _started(pid)
        parent = all_.get(pid, (0, ""))[0]
        if not parent or all_.get(parent, (0, ""))[1] != exe:
            return None
        pid = parent
    return None
