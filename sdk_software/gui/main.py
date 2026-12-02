"""Desktop entry point. --demo always uses an isolated, unused local Master."""
import argparse
import fcntl
import hashlib
import os
from pathlib import Path
import signal
import socket
import sys

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import QApplication, QMessageBox

from core.config_manager import ConfigManager
from .main_window import MainWindow


def main():
    parser = argparse.ArgumentParser(description='Korey ROS SDK · 可视化传感器管理')
    parser.add_argument('--config', help='用户 YAML 配置路径')
    parser.add_argument('--master-uri', help='覆盖本次 ROS_MASTER_URI')
    parser.add_argument('--demo', action='store_true', help='独立 ROS Master + 合成传感器消息；不连接硬件')
    parser.add_argument('--exit-after', type=float, help=argparse.SUPPRESS)
    args = parser.parse_args()
    master = args.master_uri
    if args.demo and not master:
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', 0))
            master = 'http://127.0.0.1:%d' % listener.getsockname()[1]
    elif not master:
        master = os.environ.get('ROS_MASTER_URI')
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps)
    app = QApplication(sys.argv[:1])
    app.setApplicationName('Korey ROS SDK')
    app.setOrganizationName('korey')
    try:
        manager = ConfigManager(args.config, master)
    except Exception as exc:
        QMessageBox.critical(None, '配置错误', str(exc))
        return 2
    # One GUI per user/Master avoids duplicate owned drivers across application instances.
    directory = Path(os.environ.get('XDG_RUNTIME_DIR', str(Path.home() / '.local/state/korey-ros-sdk')))
    directory.mkdir(parents=True, exist_ok=True)
    identity = manager.data['ros']['master_uri'].replace('://localhost:', '://127.0.0.1:')
    key = hashlib.sha256(identity.encode()).hexdigest()[:16]
    lock = (directory / ('korey-ros-sdk-' + key + '.lock')).open('w')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        QMessageBox.information(None, '软件已运行', '该 ROS Master 已由另一个 Korey ROS SDK 窗口管理。')
        return 1
    window = MainWindow(manager, args.demo)
    window.show()
    signal.signal(signal.SIGINT, lambda *_: window.close())
    signal.signal(signal.SIGTERM, lambda *_: window.close())
    timer = QTimer()
    timer.timeout.connect(lambda: None)
    timer.start(200)
    if args.exit_after:
        QTimer.singleShot(int(args.exit_after * 1000), window.close)
    result = app.exec_()
    lock.close()
    return result


if __name__ == '__main__':
    sys.exit(main())
