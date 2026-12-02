#!/usr/bin/python3
"""Isolated, hardware-free RGB-D/CustomMsg/IMU load and depth recovery check."""
import argparse
from collections import deque
import io
import json
import os
from pathlib import Path
import signal
import socket
import struct
import sys
import tempfile
import threading
import time

import numpy as np

from core.config_manager import ConfigManager, ROOT


def publish(mode_file):
    import rospy
    from sensor_msgs.msg import Image, Imu, CameraInfo
    from livox_ros_driver2.msg import CustomMsg, CustomPoint
    rospy.init_node('sdk_depth_load_SIMULATION', disable_signals=True)
    rospy.logwarn('SIMULATION ONLY: padded depth and fault injection; no hardware')
    stopped = threading.Event()
    signal.signal(signal.SIGINT, lambda *_: stopped.set())
    signal.signal(signal.SIGTERM, lambda *_: stopped.set())
    h, w = 480, 640
    specs = {'rgb': ('/camera/rgb/image_rect_color', Image),
             'depth': ('/camera/depth_registered/image_raw', Image),
             'rgb_info': ('/camera/rgb/camera_info', CameraInfo),
             'depth_info': ('/camera/depth/camera_info', CameraInfo),
             'lidar': ('/livox/lidar', CustomMsg), 'imu': ('/livox/imu', Imu)}
    publishers = {key: rospy.Publisher(topic, kind, queue_size=256 if key == 'imu' else 2)
                  for key, (topic, kind) in specs.items()}
    padded16 = np.full((h, w+8), 1250, dtype='<u2'); padded16[:, w:] = 0; padded16[0, 0] = 0
    padded32 = np.full((h, w+4), 2.5, dtype='>f4'); padded32[:, w:] = 0; padded32[0, 0] = np.nan
    templates = {
        'rgb': Image(height=h, width=w, encoding='rgb8', step=w*3, data=b'\x80'*(h*w*3)),
        'valid16': Image(height=h, width=w, encoding='16UC1', step=w*2+16, data=padded16.tobytes()),
        'valid32': Image(height=h, width=w, encoding='32FC1', is_bigendian=1, step=w*4+16, data=padded32.tobytes()),
        'zero': Image(height=h, width=w, encoding='16UC1', step=w*2+16, data=bytes(h*(w*2+16))),
        'malformed': Image(height=h, width=w, encoding='16UC1', step=w*2+16, data=padded16.tobytes()[:-4]),
        'rgb_info': CameraInfo(height=h, width=w, K=[525.,0.,320.,0.,525.,240.,0.,0.,1.]),
        'depth_info': CameraInfo(height=h, width=w, K=[525.,0.,320.,0.,525.,240.,0.,0.,1.]),
        'imu': Imu(),
        'lidar': CustomMsg(point_num=20000, points=[CustomPoint(x=1., y=2., z=3., offset_time=i*1000) for i in range(20000)])}
    payloads = {}
    for key, message in templates.items():
        message.header.frame_id = 'SIMULATION_'+key
        stream = io.BytesIO(); message.serialize(stream); payloads[key] = stream.getvalue()
    rates = dict(rgb=30., depth=30., rgb_info=30., depth_info=30., lidar=10., imu=200.)
    due = {key: time.monotonic() for key in rates}; mode = 'valid16'
    try:
        while not stopped.is_set():
            now = time.monotonic()
            for key, rate in rates.items():
                if now < due[key]: continue
                due[key] += 1/rate
                if key == 'depth':
                    requested = mode_file.read_text().strip()
                    if requested in ('valid16', 'valid32', 'zero', 'malformed'): mode = requested
                payload = bytearray(payloads[mode if key == 'depth' else key]); stamp = time.time_ns()
                struct.pack_into('<II', payload, 4, stamp//10**9, stamp%10**9)
                raw = rospy.AnyMsg(); raw._buff = bytes(payload); publishers[key].publish(raw)
            stopped.wait(.0005)
    finally:
        rospy.signal_shutdown('depth test stopped')


def verify(output, duration):
    from PyQt5.QtCore import QEvent
    from PyQt5.QtWidgets import QApplication
    from gui.main_window import MainWindow
    from integration_gui import pump
    output.mkdir(parents=True, exist_ok=False)
    mode_file = output/'mode'; mode_file.write_text('valid16')
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0)); master = 'http://127.0.0.1:%d' % sock.getsockname()[1]
    app = QApplication(['sdk-depth-runtime'])
    temp = tempfile.TemporaryDirectory()
    config = ConfigManager(Path(temp.name)/'settings.yaml', master)
    config.data['paths']['logs'] = str(output/'logs')
    window = MainWindow(config); snapshots = deque(maxlen=16)
    window.backend.status.connect(snapshots.append); window.show()
    checks = {}; failures = []
    def check(name, success):
        checks[name] = bool(success); print(('PASS ' if success else 'FAIL ')+name,flush=True)
        if not success: raise AssertionError(name)
    def healthy():
        return bool(snapshots and all(d['state']=='connected' for d in snapshots[-1]['devices'].values()))
    def pixels(encoding, value):
        if window.camera_view is None: return False
        data = window.camera_view.cache.get('depth', {})
        raw = data.get('raw')
        return (data.get('encoding')==encoding and raw is not None and raw.shape==(480,640)
                and float(raw[1,0])==value and float(raw[-1,-1])==value
                and data['valid_fraction']>.999)
    try:
        check('ROS initialization', pump(app, lambda:snapshots and snapshots[-1]['environment'],15))
        window.backend.processes.start('depth-load-test', [sys.executable,__file__,'--publisher','--output',str(output)])
        check('all sensor streams connected', pump(app,healthy,20))
        window.open_camera()
        check('padded uint16 pixels reach viewer',pump(app,lambda:pixels('16UC1',1250),10))
        steady = []; deadline = time.monotonic()+duration
        while time.monotonic()<deadline:
            app.processEvents(); app.sendPostedEvents(None,QEvent.DeferredDelete)
            if not healthy() or not pixels('16UC1',1250): failures.append('steady-state depth invalid');break
            if snapshots: steady.append({k:snapshots[-1]['streams'][k]['hz'] for k in ('rgb','depth','lidar','imu')})
            time.sleep(.05)
        check('sustained load without false depth alarms',not failures)
        mode_file.write_text('malformed')
        check('short depth payload rejected',pump(app,lambda:snapshots and '载荷' in snapshots[-1]['streams']['depth']['error'],8))
        mode_file.write_text('valid16')
        check('valid depth recovers after bad payload',pump(app,lambda:healthy() and pixels('16UC1',1250),8))
        mode_file.write_text('zero')
        check('real zero depth still reports partial',pump(app,lambda:snapshots and snapshots[-1]['devices']['camera']['state']=='partial' and '没有有效深度' in snapshots[-1]['streams']['depth']['quality'],8))
        mode_file.write_text('valid32')
        check('big endian padded float depth recovers',pump(app,lambda:healthy() and pixels('32FC1',2.5),8))
        window.backend.submit('save_images',str(output/'images'))
        def save_complete():
            # Metadata is written after NPY/PNG saving returns; existence of NPY
            # alone does not mean the backend has finished writing the array.
            for path in (output/'images').glob('*-metadata.json'):
                try:
                    if json.loads(path.read_text()).get('depth',{}).get('encoding')=='32FC1':
                        return True
                except (OSError,ValueError):
                    continue
            return False
        check('raw depth saved',pump(app,save_complete,8))
        saved=np.load(sorted((output/'images').glob('*-depth.npy'))[-1],allow_pickle=False)
        check('saved raw depth preserves pixels',saved.dtype.isnative and saved[1,0]==2.5 and saved[-1,-1]==2.5)
        (output/'rates.json').write_text(json.dumps(steady[-100:],indent=2))
    except Exception as error:
        failures.append(str(error))
    finally:
        window.close();checks['owned resources released']=pump(app,lambda:not window.backend.isRunning(),25) and not window.backend.processes.processes
        report=dict(passed=not failures and all(checks.values()),duration=duration,checks=checks,errors=failures)
        (output/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
        print(json.dumps(report,ensure_ascii=False),flush=True);temp.cleanup()
    return 0 if report['passed'] else 1


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',required=True)
    parser.add_argument('--duration',type=float,default=120)
    parser.add_argument('--publisher',action='store_true')
    args=parser.parse_args();output=Path(args.output).resolve()
    if args.publisher:publish(output/'mode');return 0
    return verify(output,args.duration)


if __name__=='__main__':
    raise SystemExit(main())
