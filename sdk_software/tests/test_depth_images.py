"""Depth image layout, invalid-frame recovery, and raw-value preservation."""
import struct
from pathlib import Path
import tempfile
import unittest

from cv_bridge import CvBridge
import numpy as np
from sensor_msgs.msg import Image

from core.config_manager import ConfigManager
from core.depth_image import depth_array
from core.ros_manager import RosManager


class DepthImageTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        config = ConfigManager(Path(self.directory.name) / 'config.yaml').data
        config['paths']['logs'] = self.directory.name
        self.backend = RosManager(config)
        self.backend.bridge = CvBridge()

    def convert(self, message):
        self.backend.monitor.receive('depth', message)
        self.backend.convert_images()
        return self.backend.image_cache['depth']

    def test_padded_uint16_rows_preserve_real_pixels_and_validity(self):
        message = Image(width=1, height=2, step=4, encoding='16UC1',
                        data=struct.pack('<4H', 0, 0, 1250, 0))
        result = self.convert(message)
        np.testing.assert_array_equal(result['raw'], [[0], [1250]])
        np.testing.assert_allclose(result['meters'], [[0.], [1.25]])
        self.assertEqual(result['valid_fraction'], .5)
        self.assertEqual(self.backend.monitor.snapshot()['depth']['quality'], '')

    def test_padded_float_rows_keep_nan_and_meter_values(self):
        message = Image(width=1, height=2, step=8, encoding='32FC1',
                        data=struct.pack('<4f', float('nan'), 0., 2.5, 0.))
        result = self.convert(message)
        np.testing.assert_allclose(result['raw'], [[float('nan')], [2.5]], equal_nan=True)
        self.assertEqual(result['valid_fraction'], .5)
        self.assertEqual(self.backend.monitor.snapshot()['depth']['quality'], '')

    def test_big_endian_padded_depth_is_saved_in_native_byte_order(self):
        for encoding, data, expected in (
                ('mono16', struct.pack('>4H', 1000, 0, 2000, 0), [[1000], [2000]]),
                ('32FC1', struct.pack('>4f', 1., 0., 2., 0.), [[1.], [2.]])):
            with self.subTest(encoding=encoding):
                result = self.convert(Image(width=1, height=2, step=len(data)//2,
                                            encoding=encoding, is_bigendian=1, data=data))
                np.testing.assert_array_equal(result['raw'], expected)
                np.testing.assert_allclose(result['meters'], [[1.], [2.]])
                self.assertTrue(result['raw'].dtype.isnative)

    def test_short_payload_is_rejected_and_valid_depth_recovers(self):
        valid = Image(width=1, height=2, step=4, encoding='16UC1',
                      data=struct.pack('<4H', 1000, 0, 2000, 0))
        self.convert(valid)
        invalid = Image(width=1, height=2, step=4, encoding='16UC1', data=b'\0'*6)
        self.backend.monitor.receive('depth', invalid)
        self.backend.convert_images()
        self.assertIn('载荷', self.backend.monitor.snapshot()['depth']['error'])
        np.testing.assert_array_equal(self.backend.image_cache['depth']['raw'], [[1000], [2000]])
        result = self.convert(valid)
        self.assertEqual(self.backend.monitor.snapshot()['depth']['error'], '')
        np.testing.assert_allclose(result['meters'], [[1.], [2.]])

    def test_real_zero_depth_is_still_reported_and_recovers(self):
        zero = Image(width=1, height=2, step=4, encoding='16UC1', data=b'\0'*8)
        self.assertEqual(self.convert(zero)['valid_fraction'], 0.)
        self.assertIn('没有有效深度', self.backend.monitor.snapshot()['depth']['quality'])
        valid = Image(width=1, height=2, step=4, encoding='16UC1',
                      data=struct.pack('<4H', 1000, 0, 2000, 0))
        self.convert(valid)
        self.assertEqual(self.backend.monitor.snapshot()['depth']['quality'], '')

    def test_cached_raw_depth_is_independent_of_the_input_buffer(self):
        payload = bytearray(struct.pack('<2H', 1000, 2000))
        result = self.convert(Image(width=1, height=2, step=2, encoding='16UC1', data=payload))
        payload[:] = b'\0' * 4
        np.testing.assert_array_equal(result['raw'], [[1000], [2000]])

    def test_decoder_rejects_unsupported_encoding_and_invalid_layouts(self):
        cases = [Image(width=1, height=1, step=8, encoding='64FC1', data=b'\0'*8),
                 Image(width=0, height=1, step=0, encoding='16UC1'),
                 Image(width=1, height=0, step=2, encoding='16UC1'),
                 Image(width=1, height=1, step=1, encoding='16UC1', data=b'\0'*2),
                 Image(width=1, height=2, step=4, encoding='16UC1', data=b'\0'*6)]
        for message in cases:
            with self.subTest(encoding=message.encoding, size=len(message.data)):
                with self.assertRaisesRegex(ValueError, '不支持的深度编码|尺寸、步长或载荷'):
                    depth_array(message)


if __name__ == '__main__':
    unittest.main()
