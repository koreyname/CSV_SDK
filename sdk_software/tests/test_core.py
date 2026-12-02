import copy
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest

from sensor_msgs.msg import Image, Imu
from livox_ros_driver2.msg import CustomMsg, CustomPoint

from core.config_manager import ConfigManager, validate
from core.device_manager import DeviceManager
from core.process_manager import ProcessManager
from core.topic_monitor import TopicMonitor


class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.now = 100.0
        self.monitor = TopicMonitor(3, lambda: self.now)

    def test_valid_arrivals_frequency_dropout_and_recovery(self):
        device = DeviceManager('lidar', ('lidar', 'imu'), {'message_timeout': 1, 'connection_timeout': 5}, 3)
        device.begin()
        cloud = CustomMsg(point_num=1, points=[CustomPoint(x=1, y=2, z=3)])
        imu = Imu()
        for _ in range(3):
            self.monitor.receive('lidar', cloud)
            self.monitor.receive('imu', imu)
            self.now += .1
        snapshot = self.monitor.snapshot()
        self.assertAlmostEqual(snapshot['lidar']['hz'], 10)
        self.assertEqual(device.status(snapshot)['state'], 'connected')
        self.now += 2
        self.assertEqual(device.status(self.monitor.snapshot())['state'], 'failed')
        for _ in range(3):
            self.monitor.receive('lidar', cloud)
            self.now += .1
        self.assertEqual(device.status(self.monitor.snapshot())['state'], 'partial')
        for _ in range(3):
            self.monitor.receive('imu', imu)
            self.now += .1
        self.assertEqual(device.status(self.monitor.snapshot())['state'], 'connected')

    def test_invalid_payload_and_empty_cloud_are_not_success(self):
        self.monitor.receive('rgb', Image(width=640, height=480, step=1920, encoding='rgb8', data=b'x'))
        self.assertEqual(self.monitor.snapshot()['rgb']['count'], 0)
        self.assertIn('载荷', self.monitor.snapshot()['rgb']['error'])
        self.monitor.receive('lidar', CustomMsg())
        self.assertIn('空点云', self.monitor.snapshot()['lidar']['error'])
        self.monitor.receive('lidar', CustomMsg(point_num=1, points=[CustomPoint(x=float('nan'))]))
        self.assertIn('有限坐标', self.monitor.snapshot()['lidar']['error'])
        self.monitor.receive('imu', Imu())
        bad = Imu()
        bad.angular_velocity.x = float('inf')
        self.monitor.receive('imu', bad)
        self.assertEqual(self.monitor.snapshot()['imu']['recent'], 0)

    def test_three_messages_are_required_and_zero_depth_is_partial(self):
        device = DeviceManager('camera', ('rgb', 'depth'), {'message_timeout': 1, 'connection_timeout': 5}, 3)
        device.begin(external=True)
        for _ in range(2):
            for key, msg in [('rgb', Image(width=1, height=1, step=3, encoding='rgb8', data=b'123')),
                             ('depth', Image(width=1, height=1, step=2, encoding='16UC1', data=b'\x00\x00'))]:
                self.monitor.receive(key, msg)
            self.now += .1
        self.assertEqual(device.status(self.monitor.snapshot())['state'], 'connecting')
        self.monitor.quality('depth', '没有有效深度')
        self.assertEqual(device.status(self.monitor.snapshot())['state'], 'partial')
        device.disconnect()
        self.assertEqual(device.status(self.monitor.snapshot())['state'], 'disconnected')


class ConfigTests(unittest.TestCase):
    def test_roundtrip_and_invalid_overlay_is_preserved(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'settings.yaml'
            config = ConfigManager(path)
            config.data['lidar']['host_ip'] = '192.168.1.8'
            config.save(config.data)
            self.assertEqual(ConfigManager(path).data['lidar']['host_ip'], '192.168.1.8')
            path.write_text('camera: [invalid]')
            invalid = ConfigManager(path)
            self.assertTrue(invalid.warning)
            self.assertEqual(path.read_text(), 'camera: [invalid]')

    def test_unsafe_output_and_nonfinite_values_rejected(self):
        config = ConfigManager().data
        config['visualization']['pointcloud_topic'] = config['lidar']['lidar_topic']
        with self.assertRaises(ValueError):
            validate(config)
        config = ConfigManager().data
        config['camera']['message_timeout'] = float('nan')
        with self.assertRaises(ValueError):
            validate(config)


def alive(pid):
    try:
        return Path('/proc/%d/stat' % pid).read_text().rsplit(')', 1)[1].split()[0] != 'Z'
    except FileNotFoundError:
        return False


class ProcessTests(unittest.TestCase):
    def test_supervisor_cleans_children_after_parent_is_killed(self):
        from core.config_manager import ROOT
        with tempfile.TemporaryDirectory() as folder:
            marker = Path(folder) / 'supervised-pid'
            child_code = 'from pathlib import Path; import os,sys,time; Path(sys.argv[1]).write_text(str(os.getpid())); time.sleep(60)'
            parent_code = ('import subprocess,sys,time; '
                           'subprocess.Popen([sys.executable,sys.argv[1],sys.executable,"-c",sys.argv[2],sys.argv[3]]); time.sleep(60)')
            parent = subprocess.Popen([sys.executable, '-c', parent_code, str(ROOT / 'core/supervisor.py'), child_code, str(marker)],
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                deadline = time.monotonic() + 4
                while not marker.exists() and time.monotonic() < deadline:
                    time.sleep(.02)
                pid = int(marker.read_text())
                parent.kill()
                parent.wait(timeout=2)
                deadline = time.monotonic() + 9
                while alive(pid) and time.monotonic() < deadline:
                    time.sleep(.05)
                self.assertFalse(alive(pid))
            finally:
                if parent.poll() is None:
                    parent.kill()
                    parent.wait(timeout=2)

    def test_detached_child_cleanup_duplicate_start_and_external_preservation(self):
        with tempfile.TemporaryDirectory() as folder:
            pid_file = Path(folder) / 'pid'
            sentinel = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])
            manager = ProcessManager(lambda *_: None)
            code = ('import subprocess,sys,time; from pathlib import Path; '
                    'c=subprocess.Popen([sys.executable,"-c","import time; time.sleep(60)"], start_new_session=True); '
                    'Path(sys.argv[1]).write_text(str(c.pid)); time.sleep(60)')
            try:
                self.assertTrue(manager.start('tree', [sys.executable, '-c', code, str(pid_file)]))
                self.assertFalse(manager.start('tree', [sys.executable, '-c', code, str(pid_file)]))
                deadline = time.monotonic() + 4
                while not pid_file.exists() and time.monotonic() < deadline:
                    time.sleep(.02)
                pid = int(pid_file.read_text())
                self.assertTrue(alive(pid))
                manager.shutdown()
                self.assertFalse(alive(pid))
                self.assertIsNone(sentinel.poll())
            finally:
                manager.shutdown()
                sentinel.terminate()
                sentinel.wait(timeout=3)


if __name__ == '__main__':
    unittest.main()
