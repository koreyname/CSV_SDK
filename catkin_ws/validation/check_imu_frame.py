#!/usr/bin/env python3
"""复用 catkin 的实际驱动对象，在隔离 ROS Master 上检查 IMU 发布；不打开硬件。"""
import os
from pathlib import Path
import shlex
import socket
import subprocess
import tempfile

import roslaunch


def main():
    workspace = Path(__file__).resolve().parents[1]
    build = workspace / 'build/livox_ros_driver2'
    object_dir = build / 'CMakeFiles/livox_ros_driver2_node.dir'
    variables = {}
    for line in (object_dir / 'flags.make').read_text().splitlines():
        if ' = ' in line:
            key, value = line.split(' = ', 1)
            variables[key] = shlex.split(value)
    link = shlex.split((object_dir / 'link.txt').read_text())
    with tempfile.TemporaryDirectory(prefix='check_imu_frame_') as temporary:
        temporary = Path(temporary)
        test_object = temporary / 'check.o'
        renamed_main = temporary / 'driver_main.o'
        binary = temporary / 'check_imu_frame'
        subprocess.run([link[0], *variables['CXX_DEFINES'],
                        *variables['CXX_INCLUDES'], *variables['CXX_FLAGS'],
                        '-c', str(workspace / 'validation/check_imu_frame.cpp'),
                        '-o', str(test_object)], check=True)
        original_main = 'CMakeFiles/livox_ros_driver2_node.dir/src/livox_ros_driver2.cpp.o'
        subprocess.run(['objcopy', '--redefine-sym', 'main=unused_driver_main',
                        str(build / original_main), str(renamed_main)], check=True)
        link[link.index(original_main)] = str(renamed_main)
        link[link.index('-o') + 1] = str(binary)
        link.insert(1, str(test_object))
        subprocess.run(link, cwd=str(build), check=True)
        with socket.socket() as probe:
            probe.bind(('127.0.0.1', 0))
            port = probe.getsockname()[1]
        os.environ['ROS_MASTER_URI'] = 'http://localhost:%d' % port
        os.environ['ROS_LOG_DIR'] = str(workspace / 'validation/imu_frame_roslog')
        run_id = roslaunch.rlutil.get_or_generate_uuid(None, False)
        roslaunch.configure_logging(run_id)
        parent = roslaunch.parent.ROSLaunchParent(run_id, [], is_core=True, port=port)
        try:
            parent.start()
            for args in [[], ['imu_link'], ['custom_imu_link']]:
                result = subprocess.run([str(binary), *args], text=True,
                                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        timeout=15)
                print(result.stdout, end='', flush=True)
                if result.returncode:
                    return result.returncode
        finally:
            parent.shutdown()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
