"""Noninteractive subprocess ownership; called only from the backend thread."""
import os
from pathlib import Path
import queue
import signal
import subprocess
import sys
import threading
import time

from .config_manager import ROOT


class ProcessManager:
    def __init__(self, log, environment=None):
        self.log = log
        self.environment = dict(environment or os.environ)
        self.processes = {}
        self.lines = queue.Queue(maxsize=5000)

    def active(self, key):
        return key in self.processes and self.processes[key][0].poll() is None

    def start(self, key, command):
        self.poll()
        if self.active(key):
            return False
        child = subprocess.Popen([sys.executable, str(ROOT / 'core/supervisor.py')] + list(command),
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            env=self.environment, start_new_session=True, bufsize=0)
        self.processes[key] = (child, False)
        def read_output():
            for line in iter(child.stdout.readline, b''):
                try:
                    self.lines.put_nowait((key, line.decode('utf-8', 'replace').rstrip()))
                except queue.Full:
                    pass
            child.stdout.close()
        threading.Thread(target=read_output, name='log-' + key, daemon=True).start()
        self.log('INFO', '%s 已启动（本软件管理，监督进程 PID %d）' % (key, child.pid))
        return True

    def request_stop(self, key):
        if self.active(key):
            child, _ = self.processes[key]
            self.processes[key] = (child, True)
            child.send_signal(signal.SIGTERM)

    def poll(self):
        for _ in range(250):
            try:
                key, line = self.lines.get_nowait()
            except queue.Empty:
                break
            upper = line.upper()
            level = 'ERROR' if any(t in upper for t in ('ERROR', 'FATAL', 'EXCEPTION')) else 'WARN' if 'WARN' in upper else 'INFO'
            self.log(level, '[%s] %s' % (key, line))
        exited = []
        for key, (child, stopping) in list(self.processes.items()):
            code = child.poll()
            if code is not None:
                self.log('INFO' if stopping or code == 0 else 'ERROR', '%s 已退出，返回码 %d%s' % (key, code, '（主动停止）' if stopping else ''))
                exited.append((key, code, stopping))
                del self.processes[key]
        return exited

    def shutdown(self):
        # Master stays up until driver supervisors have unregistered their ROS nodes.
        keys = [key for key in self.processes if key != 'master']
        for key in keys:
            self.request_stop(key)
        self._wait(keys)
        self.request_stop('master')
        self._wait(['master'])

    def _wait(self, keys):
        deadline = time.monotonic() + 9
        while any(self.active(k) for k in keys) and time.monotonic() < deadline:
            self.poll()
            time.sleep(.05)
        self.poll()
        if any(self.active(k) for k in keys):
            self.log('ERROR', '监督进程未及时退出，请检查日志')
