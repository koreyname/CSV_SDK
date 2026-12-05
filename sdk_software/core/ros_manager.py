"""All XML-RPC, process work and image conversion run outside the Qt GUI thread."""
import datetime
import copy
import json
import os
from pathlib import Path
import queue
import re
import socket
import shutil
import threading
import time
import traceback
from urllib.parse import urlparse
import xmlrpc.client

import cv2
import numpy as np
from PyQt5.QtCore import QThread, pyqtSignal
import yaml

from .camera_manager import CameraManager
from .config_manager import ConfigManager, validate
from .depth_image import depth_array
from .lidar_manager import LidarManager
from .process_manager import ProcessManager
from .topic_monitor import TopicMonitor


class TimeoutTransport(xmlrpc.client.Transport):
    def make_connection(self, host):
        connection = super().make_connection(host)
        connection.timeout = .6
        return connection


class RosManager(QThread):
    status = pyqtSignal(object)
    log_line = pyqtSignal(str, str)
    images_ready = pyqtSignal(object)
    shutdown_done = pyqtSignal()
    device_detached = pyqtSignal(str)
    camera_changed = pyqtSignal(object)

    def __init__(self, config, simulation=False):
        super().__init__()
        self.config = config
        self.simulation = simulation
        self.commands = queue.Queue()
        self.closing = threading.Event()
        self.monitor = TopicMonitor(config['monitor']['window_seconds'])
        minimum = config['monitor']['minimum_messages']
        self.devices = {'camera': CameraManager(config['camera'], minimum), 'lidar': LidarManager(config['lidar'], minimum)}
        self.log_directory = ConfigManager.resolve(config['paths']['logs'])
        self.log_directory.mkdir(parents=True, exist_ok=True)
        session = datetime.datetime.now().strftime('%Y%m%d-%H%M%S') + '-%d' % os.getpid()
        self.session_dir = self.log_directory / session
        self.session_dir.mkdir(parents=True, exist_ok=True)
        self.log_path = self.session_dir / 'application.log'
        self.subscribers = {}
        self.publishers = {}
        self.types = {}
        self.nodes = set()
        self.master_online = False
        self.initialized = False
        self.master_owner = '—'
        self.environment_error = ''
        self.last_graph = 0.0
        self.last_refresh = 0.0
        self.seen_images = {'rgb': 0, 'depth': 0}
        self.image_cache = {}
        self.viewer_enabled = False
        self.pending_rviz = None
        self.last_rviz_frame = ''
        self.depth_range = [config['visualization']['depth_min'], config['visualization']['depth_max']]

    def submit(self, action, value=None):
        self.commands.put((action, value))

    def log(self, level, message):
        message = re.sub(r'\x1b\[[0-9;]*m', '', str(message))
        timestamp = datetime.datetime.now().isoformat(timespec='milliseconds')
        line = '%s [%s] %s' % (timestamp, level, message)
        with self.log_path.open('a') as stream:
            stream.write(line + '\n')
        self.log_line.emit(level, line)

    def master_call(self, name, *args):
        with xmlrpc.client.ServerProxy(self.config['ros']['master_uri'], transport=TimeoutTransport()) as master:
            result = getattr(master, name)('/korey_sdk_manager', *args)
            if result[0] != 1:
                raise RuntimeError(result[1])
            return result[2]

    def probe(self):
        try:
            self.master_call('getPid')
            return True
        except (OSError, RuntimeError, xmlrpc.client.Error):
            return False

    def ensure_master(self):
        if self.probe():
            self.master_online = True
            self.master_owner = '本软件管理' if self.processes.active('master') else '外部管理'
            return True
        self.master_online = False
        uri = urlparse(self.config['ros']['master_uri'])
        local = uri.hostname in ('localhost', '127.0.0.1', '::1', socket.gethostname())
        if not self.config['ros']['auto_start_master'] or not local:
            self.log('ERROR', 'ROS Master 不可用；远程 Master 需在对应主机启动')
            return False
        self.processes.start('master', ['roscore', '-p', str(uri.port)])
        deadline = time.monotonic() + self.config['ros']['startup_timeout']
        while not self.closing.is_set() and time.monotonic() < deadline:
            if self.probe():
                self.master_online = True
                self.master_owner = '本软件管理' if self.processes.active('master') else '外部管理'
                self.log('INFO', 'ROS Master 就绪：' + self.config['ros']['master_uri'])
                return True
            self.processes.poll()
            self.closing.wait(.15)
        self.log('ERROR', 'ROS Master 启动超时')
        return False

    def initialize_ros(self):
        if self.initialized or not self.master_online:
            return
        import rospy
        from cv_bridge import CvBridge
        self.rospy = rospy
        self.bridge = CvBridge()
        rospy.init_node('korey_ros_sdk', anonymous=True, disable_signals=True)
        self.initialized = True
        self.log('INFO', 'ROS Noetic 环境已加载；仅订阅与显示，不改变采样时间戳')

    def graph(self):
        old = self.master_online
        try:
            self.publishers = dict(self.master_call('getSystemState')[0])
            self.types = dict(self.master_call('getTopicTypes'))
            self.nodes = {n for names in self.publishers.values() for n in names}
            # Include nodes with services/subscriptions but no data publishers yet.
            system = self.master_call('getSystemState')
            self.nodes.update(n for entries in system for _, names in entries for n in names)
            self.master_online = True
            self.master_owner = '本软件管理' if self.processes.active('master') else '外部管理'
            self.initialize_ros()
        except (OSError, RuntimeError, xmlrpc.client.Error):
            self.master_online = False
            self.publishers, self.types, self.nodes = {}, {}, set()
        if old != self.master_online:
            self.log('INFO' if self.master_online else 'ERROR', 'ROS Master ' + ('已恢复' if self.master_online else '连接丢失'))
        for key, device in self.devices.items():
            if not device.requested and not device.suppressed and self.has_external(key):
                device.begin(external=True)
                self.log('INFO', '%s：复用外部管理的驱动；需要持续有效消息才判定成功' % device.config['name'])
        self.update_subscriptions()

    def has_external(self, key):
        device = self.devices[key]
        if self.processes.active(key):
            if self.processes.processes[key][1]:
                self.log('INFO', device.config['name'] + ' 正在断开，请在退出后重试连接')
                return
            return False
        if key == 'camera':
            topics = (self.config[key]['rgb_topic'], self.config[key]['depth_topic'])
            known = '/' + self.config[key]['namespace'] + '/'
            return (any(self.publishers.get(t) for t in topics)
                    or '/' + self.config[key]['namespace'] in self.nodes
                    or any(n.startswith(known) and ('driver' in n or 'astraplus' in n) for n in self.nodes))
        return any(self.publishers.get(self.config[key][t]) for t in ('lidar_topic', 'imu_topic')) or any('livox_lidar_publisher' in n for n in self.nodes)

    def select_camera(self, selection):
        device = self.devices['camera']
        accepted = not device.requested and not self.processes.active('camera')
        if accepted:
            validate(selection)
            for key in ('rgb', 'depth', 'rgb_info', 'depth_info'):
                old = self.subscribers.pop(key, None)
                if old:
                    old[0].unregister()
            self.monitor.reset(('rgb', 'depth', 'rgb_info', 'depth_info'))
            self.image_cache.clear()
            self.seen_images = {'rgb': 0, 'depth': 0}
            self.config['camera'] = copy.deepcopy(selection['camera'])
            self.config['camera_profiles'] = copy.deepcopy(selection['camera_profiles'])
            self.devices['camera'] = CameraManager(self.config['camera'], self.config['monitor']['minimum_messages'])
            self.device_detached.emit('camera')
            self.log('INFO', '已选择相机：' + self.config['camera']['name'])
        else:
            self.log('WARN', '请先断开相机，等待驱动退出后再切换型号')
        self.camera_changed.emit(dict(accepted=accepted, camera=copy.deepcopy(self.config['camera']),
                                     camera_profiles=copy.deepcopy(self.config.get('camera_profiles', {}))))
        if accepted:
            self.graph()

    def update_subscriptions(self):
        if not self.initialized:
            return
        from roslib.message import get_message_class
        topics = {'rgb': ('camera', 'rgb_topic', ('sensor_msgs/Image',)),
                  'depth': ('camera', 'depth_topic', ('sensor_msgs/Image',)),
                  'rgb_info': ('camera', 'rgb_info_topic', ('sensor_msgs/CameraInfo',)),
                  'depth_info': ('camera', 'depth_info_topic', ('sensor_msgs/CameraInfo',)),
                  'lidar': ('lidar', 'lidar_topic', ('livox_ros_driver2/CustomMsg', 'sensor_msgs/PointCloud2')),
                  'imu': ('lidar', 'imu_topic', ('sensor_msgs/Imu',)),
                  'cloud': ('visualization', 'pointcloud_topic', ('sensor_msgs/PointCloud2',))}
        for key, (section, field, allowed) in topics.items():
            topic = self.config[section][field]
            kind = self.types.get(topic)
            enabled = not self.devices[section].suppressed if section in self.devices else bool(self.pending_rviz or self.processes.active('rviz') or self.processes.active('converter'))
            expected = kind in allowed and enabled and self.master_online
            old = self.subscribers.get(key)
            if old and (not expected or old[1] != kind):
                old[0].unregister()
                del self.subscribers[key]
            if kind and kind not in allowed and enabled:
                self.monitor.fail(key, '消息类型不匹配：' + kind)
            if expected and key not in self.subscribers:
                message_class = get_message_class(kind)
                if message_class is None:
                    self.monitor.fail(key, '当前环境缺少消息类：' + kind)
                    continue
                subscriber = self.rospy.Subscriber(topic, message_class, lambda msg, k=key: self.monitor.receive(k, msg),
                                                   queue_size=256 if key == 'imu' else 1,
                                                   buff_size=16 * 1024 * 1024, tcp_nodelay=True)
                self.subscribers[key] = (subscriber, kind)

    def connect_device(self, key):
        device = self.devices[key]
        if self.processes.active(key):
            device.requested, device.suppressed = True, False
            self.log('INFO', device.config['name'] + ' 驱动已由本软件启动，等待数据或先断开再重试')
            return
        if not self.ensure_master():
            device.begin()
            device.failure = 'ROS Master 不可用'
            return
        self.graph()
        if self.has_external(key):
            device.begin(external=True)
            self.log('INFO', device.config['name'] + ' 已接入外部驱动，断开只会停止本软件的订阅与可视化')
        else:
            device.begin()
            if key == 'lidar':
                for level, message in device.diagnose(self.session_dir):
                    self.log(level, message)
            command = device.command() if key == 'camera' else device.command(self.session_dir)
            self.processes.start(key, command)
        self.update_subscriptions()

    def disconnect_device(self, key):
        device = self.devices[key]
        if key == 'lidar':
            self.stop_visualization()
        device.disconnect()
        self.processes.request_stop(key)
        self.update_subscriptions()
        self.monitor.reset(('rgb', 'depth', 'rgb_info', 'depth_info') if key == 'camera' else ('lidar', 'imu', 'cloud'))
        if key == 'camera':
            self.image_cache.clear()
            self.seen_images = {'rgb': 0, 'depth': 0}
        self.device_detached.emit(key)
        self.log('INFO', device.config['name'] + (' 已分离，外部驱动继续运行' if device.external else ' 正在断开'))

    def stop_visualization(self):
        self.pending_rviz = None
        self.processes.request_stop('rviz')
        self.processes.request_stop('converter')
        self.update_subscriptions()

    def test_lidar(self):
        self.graph()
        if self.pending_rviz or self.processes.active('rviz'):
            self.log('INFO', 'LiDAR 测试窗口已经打开或正在准备')
            return
        snapshot = self.monitor.snapshot()
        device = self.devices['lidar']
        if not device.requested or snapshot['lidar']['age'] > device.config['message_timeout'] or snapshot['lidar']['recent'] < self.config['monitor']['minimum_messages']:
            self.log('WARN', '请先连接 LiDAR 并等待持续有效点云，再打开测试窗口')
            return
        topic = self.config['lidar']['lidar_topic']
        kind = self.types.get(topic)
        if kind == 'livox_ros_driver2/CustomMsg':
            output = self.config['visualization']['pointcloud_topic']
            if self.publishers.get(output):
                if self.types.get(output) != 'sensor_msgs/PointCloud2':
                    self.log('ERROR', '可视化话题已被其他类型占用：' + output)
                    return
                self.log('INFO', '复用已有 PointCloud2 可视化发布者')
            else:
                self.processes.start('converter', ['rosrun', 'sdk_cloud_converter', 'sdk_custommsg_to_pointcloud2',
                    '__name:=sdk_custommsg_to_pointcloud2_' + str(os.getpid()),
                    '_input_topic:=' + topic, '_output_topic:=' + output])
            self.pending_rviz = (output, 'cloud', time.monotonic())
        elif kind == 'sensor_msgs/PointCloud2':
            self.pending_rviz = (topic, 'lidar', time.monotonic())
            self.log('INFO', '输入已经是 PointCloud2，直接显示原始点云')
        else:
            self.log('ERROR', '消息类型不匹配：' + str(kind))
        self.update_subscriptions()

    def check_rviz(self):
        if self.pending_rviz:
            topic, key, started = self.pending_rviz
            data = self.monitor.snapshot()[key]
            if data['age'] < self.config['lidar']['message_timeout'] and data['recent'] >= self.config['monitor']['minimum_messages'] and data['frame'] and not data['error']:
                settings = self.config['visualization']
                view = yaml.safe_load(ConfigManager.resolve(settings['rviz_config']).read_text())
                manager = view['Visualization Manager']
                manager['Global Options']['Fixed Frame'] = data['frame']
                for display in manager['Displays']:
                    if display['Class'] == 'rviz/PointCloud2':
                        display['Topic'] = topic
                        display['Size (m)'] = settings['point_size']
                path = self.session_dir / 'lidar-runtime.rviz'
                path.write_text(yaml.safe_dump(view, allow_unicode=True, sort_keys=False))
                self.last_rviz_frame = data['frame']
                self.processes.start('rviz', ['rviz', '-d', str(path), '__name:=sdk_rviz_' + str(os.getpid())])
                self.pending_rviz = None
                self.log('INFO', 'RViz 已加载实际坐标系 %s，话题 %s，实时显示、不累积' % (data['frame'], topic))
            elif time.monotonic() - started > self.config['visualization']['conversion_timeout']:
                self.log('ERROR', '等待可视化点云超时，请检查转换节点、点云内容与消息类型')
                self.stop_visualization()
        elif self.processes.active('rviz'):
            key = 'cloud' if self.processes.active('converter') else 'lidar'
            frame = self.monitor.snapshot()[key]['frame']
            if frame and frame != self.last_rviz_frame:
                self.log('WARN', '点云 frame_id 已改变，请关闭并重新打开 LiDAR 测试以加载新坐标系')
                self.last_rviz_frame = frame

    def convert_images(self):
        changed = False
        for key, (count, msg) in self.monitor.image_messages().items():
            if msg is None or count == self.seen_images[key]:
                continue
            self.seen_images[key] = count
            try:
                if key == 'rgb':
                    pixels = self.bridge.imgmsg_to_cv2(msg, desired_encoding='rgb8')
                    item = dict(rgb=np.ascontiguousarray(pixels).copy(), stamp='%d.%09d' % (msg.header.stamp.secs, msg.header.stamp.nsecs))
                else:
                    raw = depth_array(msg)
                    meters = raw.astype(np.float32) * (0.001 if msg.encoding in ('16UC1', 'mono16') else 1.0)
                    valid = np.isfinite(meters) & (meters > 0)
                    self.monitor.quality('depth', '' if valid.any() else '深度帧持续到达，但没有有效深度像素；检查 USB、场景和设备状态')
                    low, high = self.depth_range
                    normalized = np.clip((meters - low) / (high - low), 0, 1)
                    colored = cv2.applyColorMap((np.nan_to_num(normalized, nan=0, posinf=0, neginf=0) * 255).astype(np.uint8), cv2.COLORMAP_TURBO)
                    colored[~valid] = 0
                    item = dict(rgb=cv2.cvtColor(colored, cv2.COLOR_BGR2RGB), raw=raw,
                                meters=meters, encoding=msg.encoding, valid_fraction=float(valid.mean()),
                                stamp='%d.%09d' % (msg.header.stamp.secs, msg.header.stamp.nsecs))
                self.image_cache[key] = item
                changed = True
            except Exception as exc:
                self.monitor.fail(key, '图像转换失败：' + str(exc))
        if changed and self.viewer_enabled:
            self.images_ready.emit(dict(self.image_cache))

    def dispatch(self, action, value):
        if action == 'select_camera':
            self.select_camera(value)
        elif action in ('connect', 'disconnect'):
            (self.connect_device if action == 'connect' else self.disconnect_device)(value)
        elif action == 'connect_all':
            for key in self.devices:
                if not self.closing.is_set():
                    self.connect_device(key)
        elif action == 'disconnect_all':
            for key in self.devices:
                self.disconnect_device(key)
        elif action == 'refresh':
            self.ensure_master()
            self.graph()
            for level, message in self.devices['lidar'].diagnose(self.session_dir):
                self.log(level, message)
        elif action == 'test_lidar':
            self.test_lidar()
        elif action == 'stop_visualization':
            self.stop_visualization()
        elif action == 'viewer':
            self.viewer_enabled = bool(value)
            if value:
                self.images_ready.emit(dict(self.image_cache))
        elif action == 'depth_range':
            self.depth_range = value
            self.seen_images['depth'] = 0
        elif action == 'save_images':
            self.save_images(Path(value))
        elif action == 'export_log':
            if Path(value).resolve() != self.log_path.resolve():
                shutil.copyfile(self.log_path, value)
            self.log('INFO', '日志已导出：' + value)

    def save_images(self, directory):
        directory.mkdir(parents=True, exist_ok=True)
        prefix = datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
        metadata = {}
        for key, item in self.image_cache.items():
            if key == 'rgb':
                if not cv2.imwrite(str(directory / (prefix + '-rgb.png')), cv2.cvtColor(item['rgb'], cv2.COLOR_RGB2BGR)):
                    raise OSError('保存 RGB 图像失败')
            else:
                raw = item['raw']
                np.save(str(directory / (prefix + '-depth.npy')), raw, allow_pickle=False)
                if raw.dtype == np.uint16:
                    if not cv2.imwrite(str(directory / (prefix + '-depth.png')), raw):
                        raise OSError('保存原始深度 PNG 失败')
            metadata[key] = {k: v for k, v in item.items() if k in ('stamp', 'encoding', 'valid_fraction')}
        if metadata:
            (directory / (prefix + '-metadata.json')).write_text(json.dumps(metadata, ensure_ascii=False, indent=2))
            self.log('INFO', '已保存当前图像和原始深度：' + str(directory))
        else:
            self.log('WARN', '当前没有可保存的图像')

    def run(self):
        environment = dict(os.environ)
        environment['ROS_MASTER_URI'] = self.config['ros']['master_uri']
        environment['ROS_LOG_DIR'] = str(self.session_dir / 'ros')
        environment['PYTHONUNBUFFERED'] = '1'
        os.environ['ROS_MASTER_URI'] = environment['ROS_MASTER_URI']
        os.environ['ROS_LOG_DIR'] = environment['ROS_LOG_DIR']
        self.processes = ProcessManager(self.log, environment)
        self.log('INFO', 'Korey ROS SDK 1.1.0 · ' + ('模拟测试模式' if self.simulation else '真实设备模式'))
        try:
            if self.simulation and self.probe():
                raise RuntimeError('模拟模式需要未使用的独立 Master 地址；拒绝向已有 Master 发布合成数据')
            if self.ensure_master():
                self.initialize_ros()
                self.graph()
                if self.simulation:
                    import sys
                    from .config_manager import ROOT
                    command = [sys.executable, str(ROOT / 'tests/simulate_sensors.py')]
                    for key in ('rgb_topic', 'depth_topic', 'rgb_info_topic', 'depth_info_topic'):
                        command.extend(['--' + key.replace('_', '-'), self.config['camera'][key]])
                    self.processes.start('simulation', command)
            while not self.closing.is_set():
                try:
                    for _ in range(20):
                        try:
                            action, value = self.commands.get_nowait()
                        except queue.Empty:
                            break
                        try:
                            self.dispatch(action, value)
                        except Exception as exc:
                            self.log('ERROR', '操作失败：' + str(exc))
                    for key, code, stopping in self.processes.poll():
                        if key in self.devices and not stopping:
                            self.devices[key].failure = '驱动已退出（返回码 %d），请检查日志' % code
                        if key == 'rviz':
                            self.processes.request_stop('converter')
                    now = time.monotonic()
                    if now - self.last_graph >= 1.0:
                        self.last_graph = now
                        self.graph()
                    if now - self.last_refresh >= 1.0 / self.config['monitor']['refresh_hz']:
                        self.last_refresh = now
                        if self.initialized:
                            self.convert_images()
                        self.check_rviz()
                        streams = self.monitor.snapshot()
                        devices = {k: d.status(streams) for k, d in self.devices.items()}
                        for key, state in devices.items():
                            device = self.devices[key]
                            marker = state['state'] + state['text']
                            if marker != device.previous:
                                level = 'ERROR' if state['state'] == 'failed' else 'WARN' if state['state'] == 'partial' else 'INFO'
                                self.log(level, device.config['name'] + '：' + state['text'] + ('；请检查 USB 连接' if key == 'camera' and state['state'] == 'failed' else ''))
                                device.previous = marker
                        self.status.emit(dict(master=self.master_online, master_owner=self.master_owner,
                            environment=self.initialized, devices=devices, streams=streams,
                            processes=list(self.processes.processes), log=str(self.log_path), simulation=self.simulation))
                except Exception:
                    self.log('ERROR', traceback.format_exc())
                self.closing.wait(.05)
        except Exception:
            self.log('ERROR', traceback.format_exc())
        finally:
            for subscriber, _ in self.subscribers.values():
                subscriber.unregister()
            self.subscribers.clear()
            if self.initialized:
                self.rospy.signal_shutdown('Korey ROS SDK closing')
            self.processes.shutdown()
            self.log('INFO', '订阅与本软件创建的进程已释放')
            self.shutdown_done.emit()
