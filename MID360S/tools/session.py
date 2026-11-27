#!/usr/bin/env python3
"""Run one foreground MID-360S application, with explicit status and stop."""
import ctypes
import fcntl
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parent.parent
LOGS = ROOT / "logs"
STATE = LOGS / "session.json"


def identity(pid):
    try:
        fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        return fields[19] if fields[0] != "Z" else None
    except (FileNotFoundError, ProcessLookupError, PermissionError):
        return None


def current():
    try:
        data = json.loads(STATE.read_text())
        if identity(data["manager_pid"]) == data["manager_identity"]:
            return data
    except (FileNotFoundError, ValueError, KeyError, ProcessLookupError):
        pass
    return None


def show(data):
    if not data:
        print("MID-360S 当前未启动。")
        return
    label = "ROS 雷达驱动" if data["mode"] == "ros" else "Livox Viewer"
    print(f'{label} 已在运行，PID {data["child_pid"]}。')
    print(f'日志：{data["log"]}')
    if data["mode"] == "ros":
        print("话题：/livox/lidar、/livox/imu；另开终端运行 rostopic list。")
    print("停止：ROS_SDK/mid360s.sh stop；重启：ROS_SDK/mid360s.sh restart " + data["mode"])


def stop():
    data = current()
    if not data:
        print("MID-360S 当前未启动。")
        return True
    try:
        os.kill(data["manager_pid"], signal.SIGINT)
    except ProcessLookupError:
        return True
    deadline = time.monotonic() + 14
    while time.monotonic() < deadline:
        if identity(data["manager_pid"]) != data["manager_identity"]:
            print("MID-360S 会话已停止，采集端口已释放。")
            return True
        time.sleep(.1)
    print("会话尚未完成退出，请检查日志；没有停止其他程序。", file=sys.stderr)
    return False


def external_livox():
    result = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            if entry.stat().st_uid != os.getuid():
                continue
            command = (entry / "cmdline").read_bytes().split(b"\0")[0].decode()
            if Path(command).name in {"LivoxViewer2", "livox_ros_driver2_node", "mid360s_sdk_example"}:
                result.append((entry.name, command))
        except (FileNotFoundError, ProcessLookupError, PermissionError, UnicodeDecodeError):
            continue
    return result


def enable_subreaper():
    # Keep orphaned ROS nodes owned by this manager even if roslaunch exits first.
    libc = ctypes.CDLL(None, use_errno=True)
    libc.prctl.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong,
                          ctypes.c_ulong, ctypes.c_ulong]
    if libc.prctl(36, 1, 0, 0, 0) != 0:  # Linux PR_SET_CHILD_SUBREAPER
        raise OSError(ctypes.get_errno(), "Cannot supervise descendant processes")


def descendants():
    records = {}
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            fields = (entry / "stat").read_text().rsplit(")", 1)[1].split()
            records[int(entry.name)] = (int(fields[1]), fields[0], fields[19])
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            continue
    family = {os.getpid()}
    while True:
        additional = {pid for pid, (parent, _, _) in records.items() if parent in family}
        if additional <= family:
            break
        family.update(additional)
    return {pid: record for pid, record in records.items()
            if pid in family and pid != os.getpid()}


def cleanup_child(child):
    for sig, duration in [(signal.SIGINT, 8), (signal.SIGTERM, 2), (signal.SIGKILL, 2)]:
        child.poll()
        members = descendants()
        alive = {pid: data for pid, data in members.items() if data[1] != "Z"}
        if not alive:
            break
        targets = {child.pid: alive[child.pid]} if sig == signal.SIGINT and child.pid in alive else alive
        for pid, (_, _, birth) in targets.items():
            if identity(pid) == birth:
                try:
                    os.kill(pid, sig)
                except ProcessLookupError:
                    pass
        deadline = time.monotonic() + duration
        while time.monotonic() < deadline:
            child.poll()
            if not any(data[1] != "Z" for data in descendants().values()):
                break
            time.sleep(.05)
    child.poll()
    for pid, (parent, state, _) in descendants().items():
        if parent == os.getpid() and state == "Z" and pid != child.pid:
            try:
                os.waitpid(pid, os.WNOHANG)
            except ChildProcessError:
                pass
    if any(data[1] != "Z" for data in descendants().values()):
        raise RuntimeError("Managed subprocesses have not finished exiting")


def start(mode, arguments):
    with (LOGS / "session.lock").open("a") as lock:
        deadline = time.monotonic() + 3
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                data = current()
                if data and data["mode"] == mode:
                    show(data)
                    return 0
                if data:
                    print("正在切换 MID-360S 运行模式……", flush=True)
                    if not stop():
                        return 1
                    deadline = time.monotonic() + 3
                    continue
                # 状态文件可能尚未写好，或旧管理器已删除状态但还没释放锁。
                if time.monotonic() >= deadline:
                    print("另一个启动请求已接管会话，请运行 mid360s.sh status。", file=sys.stderr)
                    return 1
                time.sleep(.05)
        others = external_livox()
        if others:
            for pid, command in others:
                print(f"其他入口的 Livox 程序仍在运行：PID {pid}，{command}", file=sys.stderr)
            print("请先关闭该程序；本入口不会终止其他工程的进程。", file=sys.stderr)
            return 1
        log_path = LOGS / (mode + "-runtime.log")
        enable_subreaper()
        child = subprocess.Popen([str(ROOT / ("tools/run_" + mode + ".sh")), *arguments],
                                 cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, start_new_session=True, close_fds=True)
        data = {"mode": mode, "manager_pid": os.getpid(),
                "manager_identity": identity(os.getpid()), "child_pid": child.pid,
                "child_identity": identity(child.pid), "log": str(log_path)}
        temporary = STATE.with_suffix(".tmp")
        temporary.write_text(json.dumps(data))
        temporary.replace(STATE)

        def write_output():
            with log_path.open("ab", buffering=0) as log:
                for line in iter(child.stdout.readline, b""):
                    log.write(line)
                    if mode == "ros":
                        try:
                            sys.stdout.buffer.write(line)
                            sys.stdout.buffer.flush()
                        except BrokenPipeError:
                            pass

        output = threading.Thread(target=write_output, daemon=True)
        output.start()
        print(f"已启动 {'ROS 雷达驱动' if mode == 'ros' else 'Livox Viewer'}；日志：{log_path}", flush=True)

        def interrupted(signum, frame):
            raise KeyboardInterrupt

        for sig in [signal.SIGINT, signal.SIGTERM, signal.SIGHUP]:
            signal.signal(sig, interrupted)
        try:
            return child.wait()
        except KeyboardInterrupt:
            return 0
        finally:
            for sig in [signal.SIGINT, signal.SIGTERM, signal.SIGHUP]:
                signal.signal(sig, signal.SIG_IGN)
            cleanup_child(child)
            output.join(timeout=1)
            if current() and current()["manager_pid"] == os.getpid():
                STATE.unlink(missing_ok=True)


def main():
    LOGS.mkdir(parents=True, exist_ok=True)
    arguments = sys.argv[1:]
    if not arguments or arguments[0] in {"-h", "--help"}:
        print("用法：mid360s.sh ros [ROS参数] | viewer [Viewer参数] | status | stop | restart ros|viewer")
        return 0
    action, *arguments = arguments
    if action == "status":
        show(current())
        return 0
    if action == "stop":
        return 0 if stop() else 1
    if action == "restart":
        if arguments and arguments[0] not in {"ros", "viewer"}:
            print("未知运行模式：" + arguments[0], file=sys.stderr)
            return 2
        if not stop():
            return 1
        if not arguments:
            arguments = ["ros"]
        action, *arguments = arguments
    if action not in {"ros", "viewer"}:
        print("未知运行模式：" + action, file=sys.stderr)
        return 2
    return start(action, arguments)


if __name__ == "__main__":
    raise SystemExit(main())
