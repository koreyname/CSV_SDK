#!/usr/bin/python3
"""Actual GUI/ROS graph integration. --real reuses external hardware read-only.

Run each invocation in a fresh Python process (rospy has a single init lifecycle).
"""
import argparse
import json
import os
from pathlib import Path
import signal
import socket
import sys
import tempfile
import time
import xmlrpc.client
import faulthandler

import numpy as np
from PyQt5.QtCore import Qt, QEvent
from PyQt5.QtWidgets import QApplication

from core.config_manager import ConfigManager, ROOT
from gui.main_window import MainWindow


def pump(app, predicate, timeout=15):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.processEvents()
        app.sendPostedEvents(None, QEvent.DeferredDelete)
        if predicate():
            return True
        time.sleep(.02)
    return False


def main():
    faulthandler.dump_traceback_later(60, repeat=True)
    parser = argparse.ArgumentParser()
    parser.add_argument('--real', action='store_true')
    parser.add_argument('--owned', action='store_true', help='Real hardware after the user has released external drivers')
    parser.add_argument('--rviz', action='store_true')
    parser.add_argument('--output', default=str(ROOT / 'tests/artifacts'))
    args = parser.parse_args()
    args.real = args.real or args.owned
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    app = QApplication(['sdk-integration'])
    report = {'mode': 'real-hardware' if args.real else 'simulation', 'checks': {}, 'errors': []}
    temp = tempfile.TemporaryDirectory()
    if args.real:
        master = 'http://localhost:11311'
    else:
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', 0))
            master = 'http://127.0.0.1:%d' % listener.getsockname()[1]
    config = ConfigManager(Path(temp.name) / 'config.yaml', master)
    config.data['paths']['logs'] = str(output / ('hardware-logs' if args.real else 'simulation-logs'))
    window = MainWindow(config, simulation=not args.real)
    snapshots = []
    window.backend.status.connect(lambda value: snapshots.append(value))
    window.show()
    def check(label, value):
        report['checks'][label] = bool(value)
        print(('PASS ' if value else 'FAIL ') + label, flush=True)
        if not value:
            raise AssertionError(label)
    try:
        check('GUI and ROS initialization', pump(app, lambda: snapshots and snapshots[-1]['environment'], 18))
        if args.owned:
            window.backend.submit('connect_all')
        check('sustained RGB Depth LiDAR IMU', pump(app, lambda: snapshots and all(s['state'] == 'connected' for s in snapshots[-1]['devices'].values()), 25))
        stable_started = time.monotonic()
        pump(app, lambda: time.monotonic() - stable_started >= 3.2, 4)
        snapshot = snapshots[-1]
        report['steady_state'] = snapshot
        report['master'] = master
        report['checks']['master auto-start or reuse'] = ('master' not in snapshot['processes']) if args.real and not args.owned else ('master' in snapshot['processes'])
        report['checks']['driver ownership'] = all(d['owner'] == ('本软件管理' if args.owned else '外部管理') for d in snapshot['devices'].values())
        window.grab().save(str(output / ('hardware-main.png' if args.real else 'simulation-main.png')))
        window.open_camera()
        check('RGB and Depth viewer', pump(app, lambda: window.camera_view is not None and all(k in window.camera_view.cache for k in ('rgb', 'depth'))))
        window.camera_view.hover(30, 30)
        check('depth pixel meter readout', '米' in window.camera_view.depth_value.text())
        window.camera_view.grab().save(str(output / ('hardware-camera.png' if args.real else 'simulation-camera.png')))
        images = output / ('hardware-images' if args.real else 'simulation-images')
        window.backend.submit('save_images', str(images))
        check('raw depth and RGB saved', pump(app, lambda: list(images.glob('*-depth.npy')) and list(images.glob('*-rgb.png'))))
        raw = np.load(str(sorted(images.glob('*-depth.npy'))[-1]), allow_pickle=False)
        report['depth_file'] = {'dtype': str(raw.dtype), 'shape': list(raw.shape)}
        window.camera_view.close()
        check('closing viewer leaves streams running', pump(app, lambda: window.camera_view is None and snapshots[-1]['devices']['camera']['state'] == 'connected'))
        if args.rviz:
            window.backend.submit('test_lidar')
            window.backend.submit('test_lidar')
            check('converter and RViz launch', pump(app, lambda: snapshots and 'rviz' in snapshots[-1]['processes'], 20))
            check('visualization cloud reception', pump(app, lambda: snapshots[-1]['streams']['cloud']['recent'] >= 3, 10))
            # Match a converted cloud to its original stamp while both topics run.
            import threading
            import collections
            from livox_ros_driver2.msg import CustomMsg
            from sensor_msgs.msg import PointCloud2
            from sensor_msgs.point_cloud2 import read_points
            samples, match = collections.OrderedDict(), []
            sample_lock = threading.Lock()
            def original(msg):
                with sample_lock:
                    samples[msg.header.stamp.to_nsec()] = msg
                    while len(samples) > 20:
                        samples.popitem(last=False)
            def converted(msg):
                with sample_lock:
                    source = samples.get(msg.header.stamp.to_nsec())
                    if source and source.points:
                        xyz = next(read_points(msg, field_names=('x', 'y', 'z', 'intensity')))
                        p = source.points[0]
                        match.append(msg.header.frame_id == source.header.frame_id and
                                     msg.width == len(source.points) and msg.point_step == 16 and
                                     msg.row_step == msg.width * 16 and
                                     tuple(xyz) == (p.x, p.y, p.z, float(p.reflectivity)))
            original_sub = window.backend.rospy.Subscriber('/livox/lidar', CustomMsg, original, queue_size=1)
            converted_sub = window.backend.rospy.Subscriber('/sdk/lidar/pointcloud2', PointCloud2, converted, queue_size=1)
            try:
                check('C++ wire data and timestamp preservation', pump(app, lambda: any(match), 6))
            finally:
                original_sub.unregister()
                converted_sub.unregister()
            report['checks']['original CustomMsg preserved'] = window.backend.types.get('/livox/lidar') == 'livox_ros_driver2/CustomMsg'
            report['checks']['single converter and RViz'] = list(window.backend.processes.processes).count('converter') == 1 and list(window.backend.processes.processes).count('rviz') == 1
            report['rviz_frame'] = window.backend.last_rviz_frame
            # Ask only the owned RViz node to close, like closing its independent window.
            import rosnode
            def own_nodes():
                return [name for name in rosnode.get_node_names() if name.startswith('/sdk_rviz_')]
            check('RViz node running', pump(app, own_nodes, 15))
            own = own_nodes()
            # Close only our RViz process. The backend must notice its exit and
            # clean the converter, while the driver continues to publish.
            window.backend.processes.request_stop('rviz')
            check('RViz close cleans converter', pump(app, lambda: 'rviz' not in window.backend.processes.processes and 'converter' not in window.backend.processes.processes, 12))
            check('RViz close leaves LiDAR running', snapshots[-1]['devices']['lidar']['state'] == 'connected')
            window.backend.submit('test_lidar')
            check('LiDAR test reopens once', pump(app, lambda: 'rviz' in window.backend.processes.processes, 20))
            window.backend.submit('stop_visualization')
            check('visualization stop', pump(app, lambda: 'rviz' not in window.backend.processes.processes and 'converter' not in window.backend.processes.processes, 12))
        if not args.real:
            # Stop only the owned synthetic publisher. A disconnected cable is not claimed.
            window.backend.processes.request_stop('simulation')
            check('data loss updates GUI', pump(app, lambda: all(d['state'] == 'failed' for d in snapshots[-1]['devices'].values()), 10))
        elif not args.owned:
            with xmlrpc.client.ServerProxy(master) as external:
                before = external.getPid('/sdk_test')[2]
            window.backend.submit('disconnect_all')
            check('external detach', pump(app, lambda: all(d['state'] == 'disconnected' for d in snapshots[-1]['devices'].values()), 5))
            with xmlrpc.client.ServerProxy(master) as external:
                check('external Master preserved on detach', external.getPid('/sdk_test')[2] == before)
            window.backend.submit('connect_all')
            check('external reconnect', pump(app, lambda: all(d['state'] == 'connected' for d in snapshots[-1]['devices'].values()), 15))
        else:
            window.backend.submit('disconnect_all')
            check('owned drivers stop', pump(app, lambda: all(k not in window.backend.processes.processes for k in ('camera', 'lidar')), 15))
            for _ in range(2):
                window.backend.submit('connect', 'camera')
            check('camera independent reconnect', pump(app, lambda: snapshots[-1]['devices']['camera']['state'] == 'connected', 25))
            check('LiDAR stays disconnected', 'lidar' not in window.backend.processes.processes)
            for _ in range(2):
                window.backend.submit('connect', 'lidar')
            check('LiDAR independent reconnect', pump(app, lambda: snapshots[-1]['devices']['lidar']['state'] == 'connected', 25))
    except Exception as exc:
        report['errors'].append(str(exc))
    finally:
        window.close()
        report['checks']['GUI closes with no managed processes'] = pump(app, lambda: not window.backend.isRunning(), 25) and not window.backend.processes.processes
        app.processEvents()
        if args.real and not args.owned:
            with xmlrpc.client.ServerProxy(master) as external:
                report['checks']['external Master survives GUI close'] = external.getPid('/sdk_test')[0] == 1
        path = output / ('hardware.json' if args.real else 'simulation.json')
        def finite(value):
            import math
            if isinstance(value, dict):
                return {k: finite(v) for k, v in value.items()}
            if isinstance(value, list):
                return [finite(v) for v in value]
            return None if isinstance(value, float) and not math.isfinite(value) else value
        path.write_text(json.dumps(finite(report), ensure_ascii=False, indent=2, allow_nan=False))
        print('REPORT ' + str(path), flush=True)
        faulthandler.cancel_dump_traceback_later()
        temp.cleanup()
    return 0 if not report['errors'] and all(report['checks'].values()) else 1


if __name__ == '__main__':
    sys.exit(main())
