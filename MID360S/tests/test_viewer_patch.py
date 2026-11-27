"""Exercise Viewer 2.5.5's native command setup without contacting hardware."""
import ctypes
import importlib.util
import mmap
from pathlib import Path
import platform
import shutil
import struct
import tempfile
import unittest
import zipfile


ROOT = Path(__file__).resolve().parents[2]


@unittest.skipUnless(platform.machine() == "x86_64", "Viewer is an x86_64 executable")
class ViewerPatchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix="viewer patch test ")
        cls.addClassCleanup(cls.temporary.cleanup)
        cls.root = Path(cls.temporary.name)
        cls.target = cls.root / "Viewer/LivoxViewer2/Binaries/Linux/LivoxViewer2"
        cls.target.parent.mkdir(parents=True)
        (cls.root / "logs").mkdir()
        with zipfile.ZipFile(ROOT / "vendor_assets/LivoxViewer_2.5.5_Ubuntu.zip") as archive:
            member = next(name for name in archive.namelist()
                          if name.endswith("/Binaries/Linux/LivoxViewer2"))
            with archive.open(member) as source, cls.target.open("wb") as target:
                shutil.copyfileobj(source, target)
        spec = importlib.util.spec_from_file_location(
            "viewer_patch", ROOT / "MID360S/tools/patch_viewer.py")
        cls.patch = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.patch)
        cls.patch.ROOT = cls.root
        cls.patch.TARGET = cls.target
        cls.patch.BACKUP = cls.target.with_name("LivoxViewer2.vendor-original")
        cls.patch.main()

    def command_setup(self, address, handle_offset, config_offset, marker):
        """Run the real argument-setup instructions; replace only UDP transport."""
        binary = self.target.read_bytes()
        # This pinned ELF maps executable file offsets to VA + 0x201000.
        instructions = binary[address - 0x201000:address - 0x201000 + 37]
        frame = ctypes.create_string_buffer(0x4000)
        base = ctypes.addressof(frame) + len(frame)
        label = ctypes.create_string_buffer(b"network command label")
        ctypes.c_void_p.from_address(base - 0x2c80).value = ctypes.addressof(label)
        ctypes.c_uint32.from_address(base + handle_offset).value = 2080483520
        ctypes.memmove(base + config_offset, marker, len(marker))
        received = []
        transport_type = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_uint32,
                                         ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)

        @transport_type
        def transport(handle, config, callback, user_data):
            received.append((handle, ctypes.string_at(config, len(marker)),
                             callback, user_data))
            return 0

        # Keep the original frame accesses and argument moves, including the
        # callback returned in RAX; redirect the final send to our recorder.
        code = (b"\x55\x48\x89\xfd\x48\xb8" + struct.pack("<Q", 0x3005d30)
                + instructions + b"\x48\xb8"
                + struct.pack("<Q", ctypes.cast(transport, ctypes.c_void_p).value)
                + b"\xff\xd0\x5d\xc3")
        with mmap.mmap(-1, len(code), prot=mmap.PROT_READ | mmap.PROT_WRITE | mmap.PROT_EXEC) as memory:
            memory.write(code)
            function = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p)(
                ctypes.addressof(ctypes.c_char.from_buffer(memory)))
            self.assertEqual(function(base), 0)
        self.assertEqual(len(received), 1)
        handle, config, callback, user_data = received[0]
        self.assertEqual(handle, 2080483520)
        self.assertEqual(config, marker)
        self.assertEqual(callback, 0x3005d30)
        return user_data

    def test_only_point_command_owns_shared_callback_label(self):
        point_label = self.command_setup(0x2ff5e8f, -0x3734, -0x2be0, b"POINT")
        imu_label = self.command_setup(0x2ff6035, -0x3774, -0x2c98, b"IMU")
        self.assertIsNotNone(point_label, "point callback must retain ownership of its label")
        self.assertIsNone(imu_label, "IMU ACK would reuse and free the point callback's label twice")

    def test_reapplying_patch_preserves_binary_and_vendor_backup(self):
        before = self.target.read_bytes()
        self.patch.main()
        self.assertEqual(self.target.read_bytes(), before)
        self.assertEqual(self.patch.sha(self.patch.BACKUP.read_bytes()),
                         "ffe31780bdb18b4116119a8206add843a400cb0bae8186acf274a85f1b5f5b20")


if __name__ == "__main__":
    unittest.main()
