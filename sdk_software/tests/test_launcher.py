"""The public launcher must keep app arguments out of ROS setup scripts."""
import subprocess
import unittest

from core.config_manager import ROOT


class LauncherTests(unittest.TestCase):
    def test_help_reaches_application_argument_parser(self):
        result = subprocess.run([str(ROOT/'scripts/run.sh'), '--help'],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn('--demo', result.stdout)
        self.assertIn('--master-uri', result.stdout)


if __name__ == '__main__':
    unittest.main()
