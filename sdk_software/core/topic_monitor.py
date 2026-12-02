"""ROS callbacks only update a locked latest-value mailbox. No Qt calls here."""
from collections import deque
from dataclasses import dataclass, field
import math
import threading
import time
import numpy as np


@dataclass
class Stream:
    times: deque = field(default_factory=lambda: deque(maxlen=4096))
    last: float = 0.0
    received: float = 0.0
    stamp: str = '—'
    frame: str = ''
    message_type: str = ''
    width: int = 0
    height: int = 0
    points: int = 0
    count: int = 0
    error: str = ''
    quality: str = ''
    latest: object = None


class TopicMonitor:
    def __init__(self, window=3.0, clock=time.monotonic):
        self.window = window
        self.clock = clock
        self.lock = threading.Lock()
        self.streams = {k: Stream() for k in ('rgb', 'depth', 'lidar', 'imu', 'cloud', 'rgb_info', 'depth_info')}

    @staticmethod
    def check(key, msg):
        if key in ('rgb', 'depth'):
            sizes = {'rgb8': 3, 'bgr8': 3, 'mono8': 1, 'rgba8': 4, 'bgra8': 4,
                     '16UC1': 2, 'mono16': 2, '32FC1': 4}
            allowed = ('16UC1', '32FC1', 'mono16') if key == 'depth' else ('rgb8', 'bgr8', 'mono8', 'rgba8', 'bgra8')
            if msg.encoding not in allowed:
                return '不支持的图像编码：' + msg.encoding
            if msg.width <= 0 or msg.height <= 0 or msg.step < msg.width * sizes[msg.encoding] or len(msg.data) < msg.step * msg.height:
                return '图像尺寸、步长或载荷长度无效'
        if key in ('lidar', 'cloud'):
            if msg._type == 'livox_ros_driver2/CustomMsg':
                if not msg.points:
                    return '收到空点云'
                if msg.point_num != len(msg.points):
                    return 'CustomMsg.point_num 与实际数组长度不一致'
                if not any(math.isfinite(p.x) and math.isfinite(p.y) and math.isfinite(p.z) for p in msg.points):
                    return '点云没有有限坐标'
            elif msg._type == 'sensor_msgs/PointCloud2':
                if not msg.width or not msg.height or not msg.point_step:
                    return '收到空点云'
                if msg.row_step < msg.width * msg.point_step or len(msg.data) < msg.row_step * msg.height:
                    return 'PointCloud2 尺寸或载荷无效'
                if not {'x', 'y', 'z'} <= {f.name for f in msg.fields}:
                    return 'PointCloud2 缺少 XYZ 字段'
                xyz = {f.name: f for f in msg.fields if f.name in ('x', 'y', 'z')}
                names, formats, offsets = [], [], []
                for name in ('x', 'y', 'z'):
                    f = xyz[name]
                    size = 4 if f.datatype == 7 else 8 if f.datatype == 8 else 0
                    if not size or f.count != 1 or f.offset < 0 or f.offset + size > msg.point_step:
                        return 'PointCloud2 XYZ 字段布局无效'
                    names.append(name)
                    formats.append(('>' if msg.is_bigendian else '<') + ('f4' if size == 4 else 'f8'))
                    offsets.append(f.offset)
                dtype = np.dtype(dict(names=names, formats=formats, offsets=offsets, itemsize=msg.point_step))
                points = np.ndarray((msg.height, msg.width), dtype=dtype, buffer=msg.data,
                                    strides=(msg.row_step, msg.point_step))
                if not (np.isfinite(points['x']) & np.isfinite(points['y']) & np.isfinite(points['z'])).any():
                    return '点云没有有限坐标'
            else:
                return '不支持的点云消息类型：' + msg._type
        if key == 'imu':
            values = [getattr(v, c) for v in (msg.angular_velocity, msg.linear_acceleration) for c in 'xyz']
            if not all(math.isfinite(v) for v in values):
                return 'IMU 包含非有限数值'
        return ''

    def receive(self, key, msg):
        now = self.clock()
        error = self.check(key, msg)
        with self.lock:
            stream = self.streams[key]
            stream.error = error
            stream.message_type = msg._type
            if error:
                # An invalid sample breaks the required continuous valid stream.
                stream.times.clear()
                return
            stream.times.append(now)
            stream.last = now
            stream.received = time.time()
            stream.stamp = '%d.%09d' % (msg.header.stamp.secs, msg.header.stamp.nsecs)
            stream.frame = msg.header.frame_id
            stream.count += 1
            stream.width = getattr(msg, 'width', 0)
            stream.height = getattr(msg, 'height', 0)
            stream.points = len(msg.points) if hasattr(msg, 'points') else stream.width * stream.height
            stream.latest = msg

    def fail(self, key, error):
        with self.lock:
            self.streams[key].error = error
            self.streams[key].times.clear()

    def quality(self, key, message):
        with self.lock:
            self.streams[key].quality = message

    def reset(self, keys):
        with self.lock:
            for key in keys:
                self.streams[key] = Stream()

    def snapshot(self):
        now = self.clock()
        result = {}
        with self.lock:
            for key, s in self.streams.items():
                while s.times and now - s.times[0] > self.window:
                    s.times.popleft()
                hz = ((len(s.times) - 1) / (s.times[-1] - s.times[0])) if len(s.times) > 1 and s.times[-1] > s.times[0] else 0.0
                result[key] = dict(age=now - s.last if s.last else float('inf'), hz=hz,
                    recent=len(s.times), count=s.count, received=s.received, stamp=s.stamp,
                    frame=s.frame, message_type=s.message_type, width=s.width, height=s.height,
                    points=s.points, error=s.error, quality=s.quality)
        return result

    def image_messages(self):
        with self.lock:
            return {k: (self.streams[k].count, self.streams[k].latest) for k in ('rgb', 'depth')}
