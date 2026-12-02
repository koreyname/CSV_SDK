#!/usr/bin/python3
"""Start an explicitly owned CLI session outside the GUI, verify GUI preserves it."""
import os
from pathlib import Path
import subprocess
import sys
import time
import xmlrpc.client

from core.config_manager import ROOT
from core.process_manager import ProcessManager


def main():
    environment = dict(os.environ, ROS_MASTER_URI='http://localhost:11311')
    manager = ProcessManager(lambda level, line: print(level, line, flush=True), environment)
    try:
        with xmlrpc.client.ServerProxy(environment['ROS_MASTER_URI']) as master:
            master.getPid('/external_reuse')
    except OSError:
        pass
    else:
        raise RuntimeError('请先释放 11311 的现有会话；此脚本不会接管或停止未知进程')
    try:
        manager.start('cli-sensors', [str(ROOT.parent / 'start_sensors.sh')])
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            manager.poll()
            try:
                with xmlrpc.client.ServerProxy(environment['ROS_MASTER_URI']) as master:
                    master.getPid('/external_reuse')
                break
            except OSError:
                time.sleep(.1)
        result = subprocess.run([sys.executable, str(ROOT / 'tests/integration_gui.py'), '--real', '--rviz',
                                 '--output', str(ROOT / 'tests/artifacts/external-reuse')], env=environment)
        if not manager.active('cli-sensors'):
            raise AssertionError('GUI ended external CLI session')
        print('PASS: original SDK CLI session survived GUI disconnect/reconnect/exit', flush=True)
        return result.returncode
    finally:
        manager.shutdown()


if __name__ == '__main__':
    sys.exit(main())
