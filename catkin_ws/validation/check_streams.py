#!/usr/bin/env python3
"""Measure actual camera messages for 20 seconds; save machine-readable evidence."""
import json
from pathlib import Path
import threading
import time

import numpy as np
import rospy
from sensor_msgs.msg import CameraInfo, Image, PointCloud2

rospy.init_node('astra_sdk_validation', anonymous=True)
topics = {
    '/camera/rgb/image_raw': Image,
    '/camera/depth_registered/image_raw': Image,
    '/camera/rgb/camera_info': CameraInfo,
    '/camera/depth_registered/camera_info': CameraInfo,
    '/camera/depth_registered/points': PointCloud2,
}
lock = threading.Lock()
samples = {topic: [] for topic in topics}
latest = {}


def receive(msg, topic):
    with lock:
        samples[topic].append((time.monotonic(), msg.header.stamp.to_sec()))
        latest[topic] = msg


subscribers = [rospy.Subscriber(t, cls, receive, callback_args=t, queue_size=1,
                               buff_size=16 * 1024 * 1024)
               for t, cls in topics.items()]
deadline = time.monotonic() + 20
while time.monotonic() < deadline and not rospy.is_shutdown():
    time.sleep(0.1)
for subscriber in subscribers:
    subscriber.unregister()

report = {}
passed = True
with lock:
    for topic, entries in samples.items():
        result = {'messages': len(entries)}
        good = len(entries) >= 30
        if entries:
            elapsed = entries[-1][0] - entries[0][0]
            hz = (len(entries) - 1) / elapsed if elapsed else 0
            stamps = [entry[1] for entry in entries]
            result.update(received_hz=round(hz, 2),
                          timestamps_increasing=all(b > a for a, b in zip(stamps, stamps[1:])))
            msg = latest[topic]
            result.update(width=msg.width, height=msg.height, frame_id=msg.header.frame_id)
            good = good and hz >= 10 and min(stamps) > 0 and result['timestamps_increasing']
            if isinstance(msg, Image):
                result.update(encoding=msg.encoding, bytes=len(msg.data))
                good = good and len(msg.data) == msg.step * msg.height
                if msg.encoding in ('16UC1', '32FC1'):
                    dtype = np.dtype(('>' if msg.is_bigendian else '<') +
                                     ('u2' if msg.encoding == '16UC1' else 'f4'))
                    data = np.ndarray((msg.height, msg.width), dtype=dtype,
                                      buffer=msg.data, strides=(msg.step, dtype.itemsize))
                    valid = data[np.isfinite(data) & (data > 0)]
                    result['valid_depth_fraction'] = round(valid.size / data.size, 4)
                    if valid.size:
                        result['depth_range'] = [float(valid.min()), float(valid.max())]
                    good = good and valid.size > 0
            elif isinstance(msg, CameraInfo):
                result['intrinsics'] = list(msg.K)
                good = good and msg.K[0] > 0 and msg.K[4] > 0
            else:
                result['fields'] = [field.name for field in msg.fields]
                zfield = next(field for field in msg.fields if field.name == 'z')
                z = np.ndarray((msg.height, msg.width),
                               dtype=np.dtype('>f4' if msg.is_bigendian else '<f4'),
                               buffer=msg.data, offset=zfield.offset,
                               strides=(msg.row_step, msg.point_step))
                result['valid_point_fraction'] = round(float(np.mean(np.isfinite(z) & (z > 0))), 4)
                good = good and result['valid_point_fraction'] > 0
        result['passed'] = bool(good)
        passed = passed and good
        report[topic] = result
report['passed'] = bool(passed)
output = Path(__file__).with_name('streams.json')
output.write_text(json.dumps(report, indent=2) + '\n')
print(json.dumps(report, indent=2), flush=True)
raise SystemExit(0 if passed else 1)
