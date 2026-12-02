#!/usr/bin/python3
"""Focused actual ROS graph scenarios; one isolated Master per invocation."""
import argparse
import json
from pathlib import Path
import socket
import sys
import tempfile
import time

from PyQt5.QtWidgets import QApplication
from core.config_manager import ConfigManager, ROOT
from gui.main_window import MainWindow
from integration_gui import pump


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('scenario', choices=['pc2', 'zero-depth', 'wrong-type', 'unavailable', 'missing-hardware'])
    parser.add_argument('--output', default=str(ROOT / 'tests/artifacts/scenarios'))
    args = parser.parse_args()
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    app = QApplication(['sdk-scenario'])
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        master = 'http://127.0.0.1:%d' % listener.getsockname()[1]
    temp = tempfile.TemporaryDirectory()
    config = ConfigManager(Path(temp.name) / 'settings.yaml', master)
    config.data['paths']['logs'] = str(output / args.scenario)
    if args.scenario == 'unavailable':
        config.data['ros']['auto_start_master'] = False
    if args.scenario == 'missing-hardware':
        if Path('/dev/bus/usb').exists():
            raise RuntimeError('This test requires a private /dev without USB device access')
        config.data['lidar']['host_ip'] = '192.0.2.1'
        config.data['lidar']['lidar_ip'] = '192.0.2.2'
        config.data['camera']['connection_timeout'] = 4
        config.data['lidar']['connection_timeout'] = 4
    window = MainWindow(config)
    snapshots = []
    window.backend.status.connect(snapshots.append)
    window.show()
    checks = {}
    try:
        if args.scenario == 'unavailable':
            checks['GUI responsive without Master'] = pump(app, lambda: snapshots and not snapshots[-1]['master'], 5)
            window.backend.submit('connect_all')
            checks['failed connections without crashing'] = pump(app, lambda: snapshots and all(s['state'] == 'failed' for s in snapshots[-1]['devices'].values()), 5)
        else:
            assert pump(app, lambda: snapshots and snapshots[-1]['environment'], 15)
            if args.scenario == 'missing-hardware':
                window.backend.submit('connect_all')
                checks['driver failure without GUI crash'] = pump(app, lambda: snapshots and all(s['state'] == 'failed' for s in snapshots[-1]['devices'].values()), 12)
            else:
                flags = {'pc2': ['--pc2', '--depth32'], 'zero-depth': ['--zero-depth'], 'wrong-type': ['--wrong-type']}[args.scenario]
                window.backend.processes.start('scenario', [sys.executable, str(ROOT / 'tests/simulate_sensors.py')] + flags)
                if args.scenario == 'pc2':
                    checks['PointCloud2 and 32FC1 accepted'] = pump(app, lambda: snapshots and all(s['state'] == 'connected' for s in snapshots[-1]['devices'].values()), 15)
                    window.backend.submit('test_lidar')
                    checks['direct RViz without converter'] = pump(app, lambda: 'rviz' in window.backend.processes.processes and 'converter' not in window.backend.processes.processes, 15)
                elif args.scenario == 'zero-depth':
                    checks['invalid depth gives partial connection'] = pump(app, lambda: snapshots and snapshots[-1]['devices']['camera']['state'] == 'partial' and '没有有效深度' in snapshots[-1]['streams']['depth']['quality'], 15)
                else:
                    checks['wrong message type is detected'] = pump(app, lambda: snapshots and '类型不匹配' in snapshots[-1]['streams']['lidar']['error'], 15)
        if snapshots:
            checks['status signals continue'] = len(snapshots) >= 2
    finally:
        window.close()
        checks['owned resources released'] = pump(app, lambda: not window.backend.isRunning(), 22) and not window.backend.processes.processes
        (output / (args.scenario + '.json')).write_text(json.dumps(checks, indent=2, ensure_ascii=False))
        for label, value in checks.items():
            print(('PASS ' if value else 'FAIL ') + label, flush=True)
        temp.cleanup()
    return 0 if all(checks.values()) and checks else 1


if __name__ == '__main__':
    sys.exit(main())
