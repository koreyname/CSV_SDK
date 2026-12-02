#!/usr/bin/python3
"""One owned command tree per supervisor, including children which call setsid.

Uses the existing MID360S session manager's subreaper approach. Never signals
processes found by name. Linux /proc start ticks prevent PID reuse mistakes.
"""
import ctypes
import os
from pathlib import Path
import signal
import subprocess
import sys
import time


def records():
    result = {}
    for entry in Path('/proc').iterdir():
        if entry.name.isdigit():
            try:
                parts = (entry / 'stat').read_text().rsplit(')', 1)[1].split()
                result[int(entry.name)] = (int(parts[1]), parts[0], parts[19])
            except (OSError, ValueError, IndexError):
                pass
    return result


def family():
    entries = records()
    parents = {os.getpid()}
    while True:
        children = {pid for pid, (ppid, _, _) in entries.items() if ppid in parents}
        if children <= parents:
            break
        parents.update(children)
    return {pid: r for pid, r in entries.items() if pid in parents and pid != os.getpid()}


def send(members, sig):
    current = records()
    for pid, (_, state, birth) in members.items():
        if state != 'Z' and pid in current and current[pid][2] == birth:
            try:
                os.kill(pid, sig)
            except ProcessLookupError:
                pass


def reap(child):
    child.poll()
    for pid, (ppid, state, _) in family().items():
        if ppid == os.getpid() and state == 'Z' and pid != child.pid:
            try:
                os.waitpid(pid, os.WNOHANG)
            except ChildProcessError:
                pass


def main():
    parent = os.getppid()
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(36, 1, 0, 0, 0) != 0:  # PR_SET_CHILD_SUBREAPER
        raise OSError(ctypes.get_errno(), 'subreaper unavailable')
    stopping = [False]
    def stop(*_):
        stopping[0] = True
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, stop)
    if libc.prctl(1, signal.SIGTERM, 0, 0, 0) != 0:  # PR_SET_PDEATHSIG
        raise OSError(ctypes.get_errno(), 'parent death notification unavailable')
    if os.getppid() != parent:
        return 0
    child = subprocess.Popen(sys.argv[1:], stdin=subprocess.DEVNULL, start_new_session=True)
    while child.poll() is None and not stopping[0]:
        time.sleep(.05)
    exit_code = child.poll()
    for sig, duration in ((signal.SIGINT, 4), (signal.SIGTERM, 2), (signal.SIGKILL, 1)):
        members = family()
        # Let roslaunch perform orderly shutdown first; later signals cover all descendants.
        send({child.pid: members[child.pid]} if sig == signal.SIGINT and child.pid in members else members, sig)
        deadline = time.monotonic() + duration
        while time.monotonic() < deadline:
            reap(child)
            if not any(v[1] != 'Z' for v in family().values()):
                break
            time.sleep(.05)
    reap(child)
    return exit_code if exit_code is not None and exit_code >= 0 else 0


if __name__ == '__main__':
    sys.exit(main())
