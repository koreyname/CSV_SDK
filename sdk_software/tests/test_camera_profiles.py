import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from sensor_msgs.msg import Image

from core.camera_manager import CameraManager
from core.config_manager import ConfigManager, validate
from core.ros_manager import RosManager


class CameraProfileTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / 'settings.yaml'
        self.manager = ConfigManager(self.path)

    def test_legacy_astra_config_keeps_custom_topics(self):
        self.path.write_text('camera:\n  rgb_topic: /custom/rgb\n  device_id: SERIAL123\n')
        camera = ConfigManager(self.path).data['camera']
        self.assertEqual(camera['model'], 'astra_pro_plus')
        self.assertEqual(camera['rgb_topic'], '/custom/rgb')
        self.assertIn('device_id:=SERIAL123', CameraManager(camera, 3).command())

    def test_model_only_hp60c_config_gets_native_topics_and_command(self):
        self.path.write_text('camera:\n  model: hp60c\n')
        camera = ConfigManager(self.path).data['camera']
        self.assertEqual(camera['namespace'], 'ascamera_hp60c')
        self.assertEqual(camera['depth_topic'], '/ascamera_hp60c/depth0/image_raw')
        self.assertEqual(CameraManager(camera, 3).command(),
                         ['roslaunch', 'sdk_cloud_converter', 'hp60c.launch',
                          'camera:=ascamera_hp60c', 'fps:=30'])

    def test_switch_and_restart_preserve_separate_camera_settings(self):
        self.manager.data['camera']['rgb_camera_info_url'] = 'file:///tmp/astra.yaml'
        self.manager.data['camera']['rgb_topic'] = '/custom/astra/rgb'
        hp = self.manager.camera_selection('hp60c')
        self.assertEqual(hp['camera']['rgb_camera_info_url'], '')
        hp['camera']['fps'] = 20
        hp['camera']['rgb_topic'] = '/custom/hp60c/rgb'
        astra = self.manager.camera_selection('astra_pro_plus', hp)
        self.assertEqual(astra['camera']['rgb_topic'], '/custom/astra/rgb')
        self.assertEqual(astra['camera']['rgb_camera_info_url'], 'file:///tmp/astra.yaml')
        self.manager.save(astra)
        restarted = ConfigManager(self.path)
        hp_again = restarted.camera_selection('hp60c')
        self.assertEqual(hp_again['camera']['rgb_topic'], '/custom/hp60c/rgb')
        self.assertEqual(hp_again['camera']['fps'], 20)

    def test_unknown_models_and_invalid_requested_rates_are_rejected(self):
        for value in ('30', 0, -1, True, 30.5, 121):
            with self.subTest(fps=value):
                data = copy.deepcopy(self.manager.data)
                data['camera']['fps'] = value
                with self.assertRaises(ValueError):
                    validate(data)
        with self.assertRaises(ValueError):
            self.manager.camera_selection('unknown_camera')

    def backend(self):
        data = copy.deepcopy(self.manager.data)
        data['paths']['logs'] = self.folder.name
        backend = RosManager(data)
        backend.processes = Mock()
        backend.processes.active.return_value = False
        backend.graph = Mock()
        return backend

    def test_switch_clears_old_images_and_subscriptions(self):
        backend = self.backend()
        old = Mock()
        backend.subscribers['rgb'] = (old, 'sensor_msgs/Image')
        backend.monitor.receive('rgb', Image(width=1, height=1, step=3, encoding='bgr8', data=b'123'))
        backend.image_cache['rgb'] = {'old': True}
        backend.select_camera(self.manager.camera_selection('hp60c'))
        old.unregister.assert_called_once()
        self.assertEqual(backend.monitor.snapshot()['rgb']['count'], 0)
        self.assertFalse(backend.image_cache)
        self.assertEqual(backend.devices['camera'].config['model'], 'hp60c')

    def test_active_camera_cannot_be_replaced_and_native_external_node_is_reused(self):
        backend = self.backend()
        backend.devices['camera'].begin()
        backend.select_camera(self.manager.camera_selection('hp60c'))
        self.assertEqual(backend.config['camera']['model'], 'astra_pro_plus')
        backend.devices['camera'].disconnect()
        backend.select_camera(self.manager.camera_selection('hp60c'))
        backend.nodes = {'/ascamera_hp60c'}
        self.assertTrue(backend.has_external('camera'))


if __name__ == '__main__':
    unittest.main()
