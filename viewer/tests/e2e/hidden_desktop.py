"""Windows: run this program again on a desktop of its own, so the tests' windows never show on the
screen of whoever runs them (LBD's window opens and closes many times). WebView2 works there as usual.

`run_hidden()` at the start of a program: there it starts the program again on that desktop, waits for
it and ends with its exit code (and ends it when this one is ended); in that second run it returns.
Does nothing on other systems, on GitHub (nobody looks at that screen), or with LBD_TEST_SHOW=1."""

import os
import subprocess
import sys

INSIDE = "LBD_TEST_ON_HIDDEN_DESKTOP"


def run_hidden() -> None:
    if sys.platform != "win32" or os.environ.get("CI") or os.environ.get("LBD_TEST_SHOW") or os.environ.get(INSIDE):
        return
    import ctypes
    from ctypes import wintypes as w

    class StartupInfo(ctypes.Structure):
        _fields_ = [("cb", w.DWORD), ("reserved", w.LPWSTR), ("desktop", w.LPWSTR), ("title", w.LPWSTR),
                    *((n, w.DWORD) for n in ("x", "y", "xs", "ys", "xc", "yc", "fill", "flags")),
                    ("show", w.WORD), ("cb2", w.WORD), ("reserved2", ctypes.c_void_p),
                    ("stdin", w.HANDLE), ("stdout", w.HANDLE), ("stderr", w.HANDLE)]

    class ProcessInfo(ctypes.Structure):
        _fields_ = [("process", w.HANDLE), ("thread", w.HANDLE), ("pid", w.DWORD), ("tid", w.DWORD)]

    user, kernel = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
    user.CreateDesktopW.restype = kernel.CreateJobObjectW.restype = kernel.GetStdHandle.restype = w.HANDLE
    kernel.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    kernel.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
    kernel.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
    kernel.ResumeThread.argtypes = [w.HANDLE]
    kernel.GetExitCodeProcess.argtypes = [w.HANDLE, ctypes.POINTER(w.DWORD)]
    name = "LBD-tests"
    desktop = user.CreateDesktopW(name, None, None, 0, 0x10000000, None)        # GENERIC_ALL
    job = kernel.CreateJobObjectW(None, None)
    limits = (ctypes.c_byte * 144)()                                            # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
    ctypes.c_uint32.from_buffer(limits, 16).value = 0x2000                      # ... KILL_ON_JOB_CLOSE
    kernel.SetInformationJobObject(job, 9, limits, ctypes.sizeof(limits))
    info = StartupInfo(desktop=name, flags=0x100,                               # STARTF_USESTDHANDLES
                       **{n: kernel.GetStdHandle(w.DWORD(k & 0xFFFFFFFF)) for n, k in (("stdin", -10), ("stdout", -11), ("stderr", -12))})
    info.cb = ctypes.sizeof(info)
    started = ProcessInfo()
    os.environ[INSIDE] = "1"
    command = ctypes.create_unicode_buffer(subprocess.list2cmdline([sys.executable, *sys.argv]))
    if not desktop or not kernel.CreateProcessW(None, command, None, None, True, 0x4, None, None,   # CREATE_SUSPENDED
                                                ctypes.byref(info), ctypes.byref(started)):
        print(f"no hidden desktop (error {ctypes.get_last_error()}): the window shows here", file=sys.stderr)
        return
    kernel.AssignProcessToJobObject(job, started.process)
    kernel.ResumeThread(started.thread)
    while kernel.WaitForSingleObject(started.process, 500) == 0x102:            # WAIT_TIMEOUT
        pass
    code = w.DWORD()
    kernel.GetExitCodeProcess(started.process, ctypes.byref(code))
    sys.stdout.flush()
    os._exit(code.value)
