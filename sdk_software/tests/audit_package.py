#!/usr/bin/python3
"""Inspect DEB; run its real installed modules with the source tree hidden.

Also exercises real dpkg install/remove in an isolated writable root using host
libraries and --force-depends. This is not a clean Ubuntu dependency installation.
"""
import json
import argparse
import hashlib
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent


def run(command, log=None, **kwargs):
    result = subprocess.run(command, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **kwargs)
    if log:
        Path(log).write_text(result.stdout)
    if result.returncode:
        raise RuntimeError('%s exited %d: %s' % (command[0], result.returncode, result.stdout[-3500:]))
    return result.stdout


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--skip-runtime', action='store_true')
    parser.add_argument('--hardware', action='store_true')
    parser.add_argument('--hp60c', action='store_true', help='Also verify real HP60C from the source-hidden installed package')
    args = parser.parse_args()
    artifacts = ROOT / 'tests/artifacts/package'
    artifacts.mkdir(parents=True, exist_ok=True)
    version = re.search(r'^Version: (.+)$', (ROOT / 'packaging/DEBIAN/control').read_text(), re.M)[1].strip()
    package = ROOT / 'dist' / ('korey-ros-sdk_' + version + '_amd64.deb')
    checks = {}
    run(['dpkg-deb', '--info', str(package)], artifacts / 'deb-info.txt')
    run(['dpkg-deb', '--contents', str(package)], artifacts / 'deb-contents.txt')
    work = Path(tempfile.mkdtemp(prefix='deb-audit-', dir=ROOT / 'build'))
    try:
        extraction = work / 'extracted'
        run(['dpkg-deb', '-x', str(package), str(extraction)])
        app = extraction / 'opt/korey-ros-sdk'
        required = ['gui/main.py', 'core/ros_manager.py', 'core/depth_image.py', 'core/camera_profiles.py', 'config/lidar_view.rviz',
                    'ros_ws/install/lib/astra_camera/camera_node',
                    'ros_ws/install/lib/ascamera/ascamera_node',
                    'ros_ws/install/lib/ascamera/libAngstrongCameraSdk.so',
                    'ros_ws/install/share/ascamera/configurationfiles/hp60c_v2_00_20230704_configEncrypt.json',
                    'ros_ws/install/share/sdk_cloud_converter/launch/hp60c.launch',
                    'ros_ws/install/lib/livox_ros_driver2/livox_ros_driver2_node',
                    'ros_ws/install/lib/sdk_cloud_converter/sdk_custommsg_to_pointcloud2',
                    'ros_ws/install/lib/liblivox_lidar_sdk_shared.so',
                    'ros_ws/install/lib/libOpenNI2.so',
                    'ros_ws/install/lib/OpenNI2/Drivers/liborbbec.so',
                    'ros_ws/install/lib/python3/dist-packages/livox_ros_driver2/msg/_CustomMsg.py',
                    'ros_ws/install/share/astra_camera/launch/astraproplus.launch',
                    'ros_ws/install/share/livox_ros_driver2/config/MID360s_config.json']
        checks['required runtime payload'] = all((app / p).is_file() for p in required)
        checks['HP60C vendor libraries isolated from GUI'] = (
            len(list((app / 'ros_ws/install/lib/ascamera').glob('*.so'))) == 9
            and not (app / 'ros_ws/install/lib/libAngstrongCameraSdk.so').exists()
            and not (app / 'ros_ws/install/lib/libjpeg.so').exists())
        checks['no devel space'] = not any(p.name == 'devel' for p in app.rglob('*'))
        checks['no developer paths in runtime bytes'] = not any(str(ROOT.parent).encode() in p.read_bytes() for p in app.rglob('*') if p.is_file())
        checks['desktop and narrow udev rules'] = (extraction / 'usr/share/applications/korey-ros-sdk.desktop').exists() and '0660' in (extraction / 'lib/udev/rules.d/60-korey-ros-sdk.rules').read_text()
        checks['HP60C USB rule packaged'] = all(value in (extraction / 'lib/udev/rules.d/60-korey-ros-sdk.rules').read_text()
                                               for value in ('3482', '6723', 'plugdev'))
        hashes = {str(p.relative_to(app)): hashlib.sha256(p.read_bytes()).hexdigest()
                  for name in ('core', 'gui', 'config', 'ros_ws', 'scripts', 'tests', 'packaging')
                  for p in (app / name).rglob('*') if p.is_file()}
        (artifacts / 'runtime-sha256.json').write_text(json.dumps(hashes, indent=2))
        # Load exclusively the extracted runtime from its final /opt path. The
        # original SDK directory is replaced with an empty tmpfs in this namespace.
        runtime_setup = ('set -e; source /opt/ros/noetic/setup.bash; source /opt/korey-ros-sdk/ros_ws/install/setup.bash; '
                         'export PYTHONPATH=/opt/korey-ros-sdk:$PYTHONPATH; '
                         'export LD_LIBRARY_PATH=/opt/korey-ros-sdk/ros_ws/install/lib:$LD_LIBRARY_PATH; ')
        relocation = ['bwrap', '--ro-bind', '/', '/', '--dev-bind', '/dev', '/dev', '--proc', '/proc',
            '--tmpfs', '/opt', '--ro-bind', '/opt/ros', '/opt/ros',
            '--ro-bind', str(app), '/opt/korey-ros-sdk',
            '--tmpfs', '/tmp', '--ro-bind', str(ROOT / 'tests/integration_gui.py'), '/tmp/validation.py',
            '--bind', str(artifacts), '/tmp/results', '--tmpfs', str(ROOT.parent),
            '--chdir', '/tmp', '--setenv', 'ROS_MASTER_URI', 'http://localhost:11311',
            '--setenv', 'ROS_HOME', '/tmp/ros',
            '--setenv', 'XDG_RUNTIME_DIR', '/tmp/runtime-korey',
            '--setenv', 'PYTHONPATH', '/opt/korey-ros-sdk', '--setenv', 'LD_LIBRARY_PATH', '',
            '--', '/bin/bash', '-c',
            runtime_setup + 'python3 /tmp/validation.py --rviz ' + ('--owned ' if args.hardware else '') +
            '--output /tmp/results/' + ('relocation-hardware' if args.hardware else 'relocation')]
        if not args.skip_runtime:
            run(relocation, artifacts / ('relocation-hardware.log' if args.hardware else 'relocation.log'), timeout=160)
            checks['source-hidden installed GUI ROS converter RViz' + (' with hardware' if args.hardware else '')] = True
            if args.hp60c:
                hp60c = list(relocation)
                hp60c[hp60c.index(str(ROOT / 'tests/integration_gui.py'))] = str(ROOT / 'tests/integration_hp60c.py')
                hp60c[-1] = runtime_setup + 'python3 /tmp/validation.py --hardware --output /tmp/results/relocation-hp60c'
                run(hp60c, artifacts / 'relocation-hp60c.log', timeout=180)
                checks['source-hidden installed HP60C lifecycle with hardware'] = True
        # Ordinary dpkg lifecycle with package maintainer scripts executed. Only
        # libraries are bound from the host; all package/database paths are isolated.
        rootfs = work / 'dpkg-root'
        for directory in ('bin', 'sbin', 'usr/bin', 'usr/sbin', 'usr/lib', 'lib', 'lib64', 'var/lib/dpkg/updates',
                          'var/lib/dpkg/info', 'var/lib/dpkg/triggers', 'var/lib/dpkg/parts',
                          'var/log', 'etc', 'tmp', 'dev', 'proc', 'root/.config/korey-ros-sdk', 'opt/other-ros'):
            (rootfs / directory).mkdir(parents=True, exist_ok=True)
        for source in ('/bin/sh', '/bin/tar', '/bin/rm', '/bin/mkdir', '/bin/true',
                       '/usr/bin/dpkg', '/usr/bin/dpkg-deb', '/usr/bin/dpkg-split', '/usr/bin/diff', '/sbin/ldconfig', '/sbin/start-stop-daemon'):
            shutil.copy2(source, rootfs / source.lstrip('/'))
        (rootfs / 'var/lib/dpkg/status').touch()
        (rootfs / 'root/.config/korey-ros-sdk/keep').write_text('user data')
        (rootfs / 'opt/other-ros/keep').write_text('unrelated installation')
        shutil.copy2(package, rootfs / 'package.deb')
        lifecycle = ['bwrap', '--unshare-user', '--uid', '0', '--gid', '0', '--bind', str(rootfs), '/',
            '--ro-bind', '/lib/x86_64-linux-gnu', '/lib/x86_64-linux-gnu',
            '--ro-bind', '/usr/lib/x86_64-linux-gnu', '/usr/lib/x86_64-linux-gnu',
            '--ro-bind', '/lib64', '/lib64', '--dev', '/dev', '--proc', '/proc',
            '--setenv', 'PATH', '/usr/sbin:/usr/bin:/sbin:/bin', '--', '/bin/sh', '-c',
            'set -e; dpkg --force-depends -i /package.deb; '
            'test -x /usr/bin/korey-ros-sdk; test -f /usr/share/applications/korey-ros-sdk.desktop; '
            'dpkg --remove korey-ros-sdk; test ! -e /usr/bin/korey-ros-sdk; '
            'test -f /root/.config/korey-ros-sdk/keep; test -f /opt/other-ros/keep; '
            'echo DPKG_INSTALL_REMOVE_PASS']
        run(lifecycle, artifacts / 'dpkg-lifecycle.log', timeout=40)
        checks['dpkg install and remove in isolated root'] = True
        checks['user data and unrelated ROS preserved'] = True
    except Exception as exc:
        checks['error'] = str(exc)
    finally:
        shutil.rmtree(work)
    (artifacts / 'audit.json').write_text(json.dumps(checks, indent=2, ensure_ascii=False))
    print(json.dumps(checks, indent=2, ensure_ascii=False), flush=True)
    return 0 if 'error' not in checks and all(checks.values()) else 1


if __name__ == '__main__':
    sys.exit(main())
