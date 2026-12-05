#!/usr/bin/python3
"""Exercise the real HP60C through the GUI on an isolated test Master.

Requires --hardware and a released HP60C. Stops only processes created by this test.
"""
import argparse
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import tempfile
import time
import xmlrpc.client

import numpy as np
from PyQt5.QtCore import QEvent
from PyQt5.QtWidgets import QApplication

from core.config_manager import ConfigManager, ROOT
from gui.main_window import MainWindow


def pump(app, predicate, seconds=20):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        app.processEvents()
        app.sendPostedEvents(None, QEvent.DeferredDelete)
        if predicate():
            return True
        time.sleep(.02)
    return False


def stop(process):
    if process and process.poll() is None:
        process.send_signal(signal.SIGINT)
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGTERM)
            process.wait(timeout=6)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--hardware', action='store_true', required=True)
    parser.add_argument('--output', default=str(ROOT / 'tests/artifacts/hp60c'))
    args = parser.parse_args()
    output = Path(args.output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    app = QApplication(['hp60c-hardware-integration'])
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        port = listener.getsockname()[1]
    master_uri = 'http://127.0.0.1:%d' % port
    environment = dict(os.environ, ROS_MASTER_URI=master_uri, ROS_LOG_DIR=str(output / 'ros'))
    master_log = (output / 'master.log').open('w')
    master = subprocess.Popen(['roscore', '-p', str(port)], env=environment,
                              stdout=master_log, stderr=subprocess.STDOUT, start_new_session=True)
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        try:
            with xmlrpc.client.ServerProxy(master_uri) as server:
                if server.getPid('/hp60c_test')[0] == 1:
                    break
        except OSError:
            pass
        time.sleep(.1)
    else:
        stop(master)
        raise RuntimeError('Test ROS Master did not start')
    external = None
    external_log = (output / 'external-camera.log').open('w')
    report = {'master': master_uri, 'checks': {}, 'errors': []}
    folder = tempfile.TemporaryDirectory()
    manager = ConfigManager(Path(folder.name) / 'settings.yaml', master_uri)
    manager.data['paths']['logs'] = str(output / 'sessions')
    window = MainWindow(manager)
    snapshots = []
    window.backend.status.connect(snapshots.append)
    window.show()

    def check(label, value):
        report['checks'][label] = bool(value)
        print(('PASS ' if value else 'FAIL ') + label, flush=True)
        if not value:
            raise AssertionError(label)

    def connected():
        return bool(snapshots and snapshots[-1]['devices']['camera']['state'] == 'connected')

    def disconnected():
        return (bool(snapshots) and snapshots[-1]['devices']['camera']['state'] == 'disconnected'
                and 'camera' not in snapshots[-1]['processes'] and window.camera_selector.isEnabled())

    def choose(model):
        window.camera_selector.setCurrentIndex(window.camera_selector.findData(model))
        return pump(app, lambda: window.config['camera']['model'] == model and not window.camera_switch_pending
                    and window.camera_card.connect_button.isEnabled())

    try:
        check('GUI initialized on isolated Master', pump(app, lambda: snapshots and snapshots[-1]['environment'], 20))
        check('HP60C selected from main window', choose('hp60c'))
        check('HP60C selection persisted', ConfigManager(manager.path).data['camera']['model'] == 'hp60c')
        window.camera_card.connect_button.click()
        check('owned HP60C sustained valid RGB and depth', pump(app, connected, 30))
        check('connected camera model cannot be switched', not window.camera_selector.isEnabled())
        check('driver ownership', snapshots[-1]['devices']['camera']['owner'] == '本软件管理')
        import rosnode
        import rosgraph
        node_api = rosnode.get_api_uri(rosgraph.Master('/hp60c_test'), '/ascamera_hp60c')
        with xmlrpc.client.ServerProxy(node_api) as node:
            pid = node.getPid('/hp60c_test')[2]
        executable = Path('/proc/%d/exe' % pid).resolve()
        check('driver uses software install tree', executable == ROOT / 'ros_ws/install/lib/ascamera/ascamera_node')
        check('requested frame rate remains 30', window.backend.rospy.get_param('/ascamera_hp60c/fps') == 30)
        for _ in range(2):
            window.backend.submit('connect', 'camera')
        until = time.monotonic() + 3.5
        pump(app, lambda: time.monotonic() >= until, 4)
        with xmlrpc.client.ServerProxy(node_api) as node:
            check('duplicate connect keeps same camera process', node.getPid('/hp60c_test')[2] == pid)

        # RViz is commonly opened after the software has started RGB/depth.
        # A published topic alone does not prove that the SDK can enable XYZ later.
        from sensor_msgs.msg import PointCloud2
        clouds = []

        def receive_cloud(message):
            offsets = {field.name: field.offset for field in message.fields}
            dtype = np.dtype({'names': ['x', 'y', 'z'], 'formats': ['<f4'] * 3,
                              'offsets': [offsets[name] for name in ('x', 'y', 'z')],
                              'itemsize': message.point_step})
            points = np.ndarray((message.height, message.width), dtype=dtype,
                                buffer=message.data, strides=(message.row_step, message.point_step))
            valid = np.isfinite(points['x']) & np.isfinite(points['y']) & np.isfinite(points['z']) & (points['z'] > 0)
            clouds.append({'time': time.monotonic(), 'frame': message.header.frame_id,
                           'points': message.width * message.height, 'valid_points': int(valid.sum())})

        topic = '/' + window.config['camera']['namespace'] + '/depth0/points'
        cloud_subscriber = window.backend.rospy.Subscriber(topic, PointCloud2, receive_cloud, queue_size=1,
                                                          buff_size=8 * 1024 * 1024)
        try:
            check('late RViz pointcloud subscription receives sustained XYZ', pump(app, lambda: len(clouds) >= 30, 15))
            check('pointcloud has valid geometry in registered color frame', clouds[-1]['valid_points'] > 0
                  and clouds[-1]['frame'] == snapshots[-1]['streams']['depth']['frame'])
            check('RGB and depth continue while pointcloud is subscribed',
                  all(snapshots[-1]['streams'][key]['age'] < 1 for key in ('rgb', 'depth')))
            report['pointcloud'] = dict(clouds[-1], topic=topic,
                hz=(len(clouds) - 1) / (clouds[-1]['time'] - clouds[0]['time']))
        finally:
            cloud_subscriber.unregister()
        until = time.monotonic() + 3
        pump(app, lambda: time.monotonic() >= until, 4)
        clouds.clear()
        cloud_subscriber = window.backend.rospy.Subscriber(topic, PointCloud2, receive_cloud, queue_size=1,
                                                          buff_size=8 * 1024 * 1024)
        try:
            check('closing and reopening RViz restores pointcloud', pump(app, lambda: len(clouds) >= 15, 12))
        finally:
            cloud_subscriber.unregister()
        report['streams'] = {key: {k: snapshots[-1]['streams'][key][k]
                                  for k in ('hz', 'count', 'width', 'height', 'frame', 'quality', 'error')}
                             for key in ('rgb', 'depth', 'rgb_info', 'depth_info')}
        window.grab().save(str(output / 'hp60c-main.png'))
        window.camera_card.test_button.click()
        check('both live image previews', pump(app, lambda: window.camera_view is not None
              and all(key in window.camera_view.cache for key in ('rgb', 'depth'))))
        check('viewer identifies selected camera', window.camera_view.windowTitle().startswith('HP60C'))
        check('valid uint16 depth preserved', str(window.camera_view.cache['depth']['raw'].dtype) == 'uint16'
              and window.camera_view.cache['depth']['valid_fraction'] > 0)
        window.camera_view.grab().save(str(output / 'hp60c-preview.png'))
        window.camera_card.disconnect_button.click()
        check('disconnect stops driver and closes preview', pump(app, lambda: disconnected() and window.camera_view is None, 18))
        check('Astra can still be selected', choose('astra_pro_plus'))
        check('Astra native topics restored', window.config['camera']['rgb_topic'] == '/camera/rgb/image_rect_color')
        check('HP60C can be selected again', choose('hp60c'))
        window.camera_card.connect_button.click()
        check('HP60C reconnect succeeds', pump(app, connected, 30))
        check('LiDAR was not started', 'lidar' not in window.backend.processes.processes)
        window.camera_card.disconnect_button.click()
        check('driver released before external reuse check', pump(app, disconnected, 18))
        external = subprocess.Popen(window.backend.devices['camera'].command(),
            env=window.backend.processes.environment, stdout=external_log,
            stderr=subprocess.STDOUT, start_new_session=True)
        check('external camera found', pump(app, lambda: '/ascamera_hp60c' in window.backend.nodes, 15))
        window.camera_card.connect_button.click()
        check('external HP60C reused with live images', pump(app, connected, 30))
        check('external ownership retained', snapshots[-1]['devices']['camera']['owner'] == '外部管理'
              and 'camera' not in window.backend.processes.processes)
        window.camera_card.disconnect_button.click()
        check('external detach leaves driver alive', pump(app, disconnected) and external.poll() is None)
    except Exception as exc:
        report['errors'].append(str(exc))
        print('ERROR', str(exc), flush=True)
    finally:
        window.close()
        report['checks']['GUI closes with no managed processes'] = (
            pump(app, lambda: not window.backend.isRunning(), 25) and not window.backend.processes.processes)
        report['checks']['external test Master preserved'] = master.poll() is None
        if external is not None:
            report['checks']['external driver preserved on GUI close'] = external.poll() is None
        stop(external)
        stop(master)
        master_log.close()
        external_log.close()
        folder.cleanup()
        (output / 'hardware.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
        print('REPORT', output / 'hardware.json', flush=True)
    return 0 if not report['errors'] and all(report['checks'].values()) else 1


if __name__ == '__main__':
    raise SystemExit(main())
