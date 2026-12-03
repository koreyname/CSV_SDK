#!/usr/bin/env python3
"""Compile the current production functions and verify their outgoing TF graph.

The recorder replaces only the external ROS TF transport. Transform calculation
and Depth CameraInfo selection are extracted verbatim from each current source;
neither closed SDK functions nor real camera handles are used.
"""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

WORKSPACE = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("--source-root", type=Path, default=WORKSPACE / "src")
options, test_args = parser.parse_known_args()


def extract_function(source, signature):
    start = source.index(signature)
    opening = source.index("{", start)
    depth = 0
    for position in range(opening, len(source)):
        if source[position] == "{":
            depth += 1
        elif source[position] == "}":
            depth -= 1
            if depth == 0:
                return source[start:position + 1]
    raise ValueError("Unclosed function: " + signature)


class TfGraphRegression(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix="hp60c_tf_regression_")
        cls.addClassCleanup(cls.temporary.cleanup)
        cls.executables = {}
        harness = (WORKSPACE / "validation/tf_regression_harness.cpp").read_text()
        for package in ("ascamera", "as_nodelet"):
            package_dir = options.source_root.resolve() / package
            source = (package_dir / "src/CameraPublisher.cpp").read_text()
            functions = "\n\n".join(extract_function(source, signature) for signature in (
                "void CameraPublisher::tfPublisher(",
                "int CameraPublisher::genRosDepthCamInfo(",
            ))
            generated = Path(cls.temporary.name) / (package + ".cpp")
            generated.write_text(harness.replace("// PRODUCTION_FUNCTIONS", functions))
            executable = generated.with_suffix("")
            command = ["g++", "-std=c++14", "-Wall", "-Wextra", str(generated),
                       "-I" + str(package_dir / "libs/include"),
                       "-I/opt/ros/noetic/include", "-L/opt/ros/noetic/lib",
                       "-Wl,-rpath,/opt/ros/noetic/lib", "-lrostime", "-pthread",
                       "-o", str(executable)]
            result = subprocess.run(command, capture_output=True, text=True)
            if result.returncode:
                raise RuntimeError("Test harness compile failed:\n" + result.stdout + result.stderr)
            cls.executables[package] = executable

    def check_case(self, case):
        for package, executable in self.executables.items():
            with self.subTest(package=package):
                result = subprocess.run([str(executable), case], capture_output=True,
                                        text=True, timeout=10)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_registered_depth_does_not_overwrite_physical_rgb_transform(self):
        self.check_case("registered")

    def test_raw_depth_retains_physical_calibration(self):
        self.check_case("raw")

    def test_disabled_tf_emits_nothing(self):
        self.check_case("disabled")

    def test_unknown_camera_emits_nothing(self):
        self.check_case("unknown_handle")

    def test_depth_only_camera_retains_depth_edge(self):
        self.check_case("depth_only")

    def test_multiple_cameras_keep_distinct_physical_edges(self):
        self.check_case("multi_camera")

    def test_registered_depth_uses_rgb_intrinsics(self):
        self.check_case("registered_info")

    def test_raw_depth_uses_ir_intrinsics(self):
        self.check_case("raw_info")


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0], "-v"] + test_args)
