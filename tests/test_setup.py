"""Run the real prepare-only setup command in disposable checkout directories."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


class SetupTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='ros sdk migration ')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        source = Path(__file__).resolve().parents[1] / 'scripts/setup.sh'
        self.assertTrue(source.is_file(), 'migration setup script is missing')
        (self.root / 'scripts').mkdir()
        shutil.copyfile(source, self.root / 'scripts/setup.sh')
        for name in ['ros_astra_camera', 'livox_ros_driver2']:
            (self.root / name).mkdir()

    def run_setup(self, *args):
        return subprocess.run(['bash', str(self.root / 'scripts/setup.sh'), *args],
                              capture_output=True, text=True, timeout=15)

    def test_prepare_creates_relative_links_and_is_repeatable(self):
        for _ in range(2):
            result = self.run_setup('--prepare-only')
            self.assertEqual(result.returncode, 0, result.stderr)
            for package in ['astra_camera', 'livox_ros_driver2']:
                link = self.root / 'catkin_ws/src' / package
                self.assertFalse(os.path.isabs(os.readlink(link)))
                target = 'ros_astra_camera' if package == 'astra_camera' else package
                self.assertEqual(link.resolve(), self.root / target)

    def test_prepare_repairs_old_absolute_source_link(self):
        source = self.root / 'catkin_ws/src'
        source.mkdir(parents=True)
        (source / 'astra_camera').symlink_to('/old/machine/ros_astra_camera')
        result = self.run_setup('--prepare-only')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((source / 'astra_camera').resolve(), self.root / 'ros_astra_camera')

    def test_existing_real_source_directory_is_preserved(self):
        source = self.root / 'catkin_ws/src/astra_camera'
        source.mkdir(parents=True)
        (source / 'user_source.cpp').write_text('user data')
        result = self.run_setup('--prepare-only')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual((source / 'user_source.cpp').read_text(), 'user data')

    def test_invalid_options_do_not_create_workspace(self):
        for args in [('--invalid',), ('--jobs', '0')]:
            result = self.run_setup(*args)
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertFalse((self.root / 'catkin_ws').exists())


if __name__ == '__main__':
    unittest.main()
