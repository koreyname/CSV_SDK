"""Exercise actual launcher processes with isolated, harmless backends."""
import json
import os
import signal
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest

SOURCE = Path(__file__).resolve().parents[1] / "tools/session.py"


class SessionTest(unittest.TestCase):
    def setUp(self):
        self.assertTrue(SOURCE.is_file(), "session controller has not been implemented")
        self.temporary = tempfile.TemporaryDirectory(prefix="mid360s-session-test-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        (self.root / "tools").mkdir()
        (self.root / "logs").mkdir()
        self.program = self.root / "tools/session.py"
        shutil.copyfile(SOURCE, self.root / 'tools/session_impl.py')
        # 隔离真实主机上正在运行的驱动；进程管理本身仍运行真实实现。
        self.program.write_text(
            "import session_impl\n"
            "session_impl.external_livox = lambda: []\n"
            "raise SystemExit(session_impl.main())\n")
        for mode in ["ros", "viewer"]:
            backend = self.root / (mode + ".py")
            backend.write_text("import time\nwhile True: time.sleep(.1)\n")
            script = self.root / ("tools/run_" + mode + ".sh")
            script.write_text("#!/bin/sh\nexec /usr/bin/python3 '" + str(backend) + "'\n")
            script.chmod(0o755)
        self.processes = []
        self.addCleanup(self.cleanup_processes)

    def call(self, *args):
        return subprocess.run(["python3", str(self.program), *args],
                              capture_output=True, text=True, timeout=15)

    def start(self, mode):
        process = subprocess.Popen(["python3", str(self.program), mode],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.processes.append(process)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            state = self.root / "logs/session.json"
            if state.exists():
                data = json.loads(state.read_text())
                if data["mode"] == mode:
                    return data
            if process.poll() is not None:
                self.fail("launcher exited before starting " + mode)
            time.sleep(.05)
        self.fail("launcher did not start " + mode)

    def cleanup_processes(self):
        self.call("stop")
        for process in self.processes:
            process.wait(timeout=15)

    def test_stop_idle_is_successful(self):
        self.assertEqual(self.call("stop").returncode, 0)

    def test_external_process_is_refused_and_left_running(self):
        # 单独使用真实外部进程检测，验证保护逻辑不被测试隔离掩盖。
        self.program.write_text("import session_impl\nraise SystemExit(session_impl.main())\n")
        executable = self.root / 'livox_ros_driver2_node'
        executable.symlink_to(shutil.which('sleep'))
        external = subprocess.Popen([str(executable), '30'])
        def cleanup_external():
            if external.poll() is None:
                external.terminate()
            external.wait(timeout=5)
        self.addCleanup(cleanup_external)
        result = self.call('ros')
        self.assertEqual(result.returncode, 1)
        self.assertFalse((self.root / 'logs/session.json').exists())
        self.assertIsNone(external.poll(), 'external process was stopped')

    def test_repeated_start_reuses_session_and_stop_releases_it(self):
        first = self.start("ros")
        self.assertEqual(self.call("ros").returncode, 0)
        current = json.loads((self.root / "logs/session.json").read_text())
        self.assertEqual(current["child_pid"], first["child_pid"])
        self.assertEqual(self.call("stop").returncode, 0)
        self.assertFalse((self.root / "logs/session.json").exists())

    def test_switch_stops_old_mode_before_starting_new_mode(self):
        first = self.start("ros")
        second = self.start("viewer")
        self.assertNotEqual(second["child_pid"], first["child_pid"])
        self.processes[0].wait(timeout=5)
        self.assertEqual(self.call("status").returncode, 0)
        self.assertEqual(self.call("stop").returncode, 0)

    def test_stop_removes_detached_backend_child(self):
        pidfile = self.root / "worker.pid"
        (self.root / "ros.py").write_text(
            "import subprocess,sys,time\n"
            "p=subprocess.Popen([sys.executable,'-c','import signal,time; signal.signal(signal.SIGINT,signal.SIG_IGN); time.sleep(120)'],start_new_session=True)\n"
            f"open({str(pidfile)!r},'w').write(str(p.pid))\n"
            "while True:time.sleep(.1)\n")
        self.start("ros")
        deadline = time.monotonic() + 3
        while not pidfile.exists() and time.monotonic() < deadline:
            time.sleep(.05)
        pid = int(pidfile.read_text())
        def remove_worker():
            try: os.kill(pid,signal.SIGKILL)
            except ProcessLookupError: pass
        self.addCleanup(remove_worker)
        self.assertEqual(self.call("stop").returncode, 0)
        status = Path(f"/proc/{pid}/stat")
        alive = status.exists() and status.read_text().rsplit(')',1)[1].split()[0] != 'Z'
        self.assertFalse(alive, "detached backend child survived stop")

    def test_switch_waits_for_previous_manager_to_release_lock(self):
        fixture = self.root / "slow_owner.py"
        fixture.write_text(
            "import fcntl,json,os,pathlib,signal,time\n"
            f"root=pathlib.Path({str(self.root)!r})\n"
            "lock=(root/'logs/session.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX)\n"
            "pid=os.getpid();identity=pathlib.Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()[19]\n"
            "state=root/'logs/session.json'\n"
            "def stop(s,f):\n state.unlink();time.sleep(.4);raise SystemExit(0)\n"
            "signal.signal(signal.SIGINT,stop)\n"
            "state.write_text(json.dumps(dict(mode='ros',manager_pid=pid,manager_identity=identity,child_pid=pid,child_identity=identity,log='test')))\n"
            "while True:time.sleep(.1)\n")
        owner = subprocess.Popen(["python3",str(fixture)])
        self.processes.append(owner)
        deadline = time.monotonic() + 3
        while not (self.root/'logs/session.json').exists() and time.monotonic()<deadline:
            time.sleep(.05)
        self.start("viewer")
        owner.wait(timeout=3)

    def test_invalid_restart_preserves_running_session(self):
        first = self.start("ros")
        self.assertEqual(self.call("restart","invalid").returncode,2)
        self.assertTrue((self.root/'logs/session.json').exists(),"invalid argument stopped active session")
        self.assertEqual(json.loads((self.root/'logs/session.json').read_text())["child_pid"],first["child_pid"])


if __name__ == "__main__":
    unittest.main()
