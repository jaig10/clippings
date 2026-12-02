"""Windows Job Object containment for Runner-owned subprocesses."""

import ctypes
from ctypes import wintypes as win
import time


class BasicLimits(ctypes.Structure):
    _fields_ = [
        ("process_time", ctypes.c_longlong), ("job_time", ctypes.c_longlong),
        ("flags", win.DWORD), ("min_working_set", ctypes.c_size_t),
        ("max_working_set", ctypes.c_size_t), ("process_limit", win.DWORD),
        ("affinity", ctypes.c_size_t), ("priority", win.DWORD), ("scheduling", win.DWORD),
    ]


class ExtendedLimits(ctypes.Structure):
    _fields_ = [
        ("basic", BasicLimits), ("io", ctypes.c_ulonglong * 6),
        ("memory", ctypes.c_size_t * 4),
    ]


class Accounting(ctypes.Structure):
    _fields_ = [("time", ctypes.c_longlong * 4), ("faults", win.DWORD),
                ("total", win.DWORD), ("active", win.DWORD), ("terminated", win.DWORD)]


kernel = ctypes.WinDLL("kernel32", use_last_error=True)


def api(name, return_type, *args):
    method = getattr(kernel, name)
    method.restype, method.argtypes = return_type, args
    return method


create_job = api("CreateJobObjectW", win.HANDLE, ctypes.c_void_p, win.LPCWSTR)
set_job = api("SetInformationJobObject", win.BOOL, win.HANDLE, ctypes.c_int, ctypes.c_void_p, win.DWORD)
query_job = api("QueryInformationJobObject", win.BOOL, win.HANDLE, ctypes.c_int, ctypes.c_void_p,
                win.DWORD, ctypes.c_void_p)
assign_process = api("AssignProcessToJobObject", win.BOOL, win.HANDLE, win.HANDLE)
in_job = api("IsProcessInJob", win.BOOL, win.HANDLE, win.HANDLE, ctypes.POINTER(win.BOOL))
terminate_job = api("TerminateJobObject", win.BOOL, win.HANDLE, win.UINT)
open_process = api("OpenProcess", win.HANDLE, win.DWORD, win.BOOL, win.DWORD)
close_handle = api("CloseHandle", win.BOOL, win.HANDLE)
wait_process = api("WaitForSingleObject", win.DWORD, win.HANDLE, win.DWORD)
filetime = ctypes.POINTER(win.FILETIME)
process_times = api("GetProcessTimes", win.BOOL, win.HANDLE, filetime, filetime, filetime, filetime)


def check(result):
    if not result:
        raise ctypes.WinError(ctypes.get_last_error())
    return result


def created_at(handle):
    created, exited, system, user = (win.FILETIME() for _ in range(4))
    check(process_times(handle, ctypes.byref(created), ctypes.byref(exited),
                        ctypes.byref(system), ctypes.byref(user)))
    return created.dwHighDateTime << 32 | created.dwLowDateTime


def wrapper_alive(pid, creation):
    handle = open_process(0x101000, False, pid)  # synchronize, query limited information
    if not handle:
        if ctypes.get_last_error() == 87:  # no process with that PID
            return False
        check(handle)
    try:
        return created_at(handle) == creation and wait_process(handle, 0) != 0
    finally:
        close_handle(handle)


class WindowsJob:
    def __enter__(self):
        self.handle = check(create_job(None, None))
        limits = ExtendedLimits()
        limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        try:
            check(set_job(self.handle, 9, ctypes.byref(limits), ctypes.sizeof(limits)))
        except OSError:
            close_handle(self.handle)
            raise
        return self

    def assign(self, pid):
        handle = check(open_process(0x1101, False, pid))  # query limited, set quota, terminate
        try:
            member = win.BOOL()
            check(in_job(handle, self.handle, ctypes.byref(member)))
            if not member.value:
                check(assign_process(self.handle, handle))
            return created_at(handle)
        finally:
            close_handle(handle)

    def counts(self):
        stats = Accounting()
        check(query_job(self.handle, 1, ctypes.byref(stats), ctypes.sizeof(stats), None))
        return stats.active, stats.total

    def cleanup(self, grace):
        active, total = self.counts()
        if not active:
            return total
        check(terminate_job(self.handle, 130))
        deadline = time.monotonic() + grace
        while time.monotonic() < deadline:
            if self.counts()[0] == 0:
                return total
            time.sleep(0.05)
        raise RuntimeError("Windows Job Object still has active processes after termination.")

    def __exit__(self, *_exc):
        close_handle(self.handle)
