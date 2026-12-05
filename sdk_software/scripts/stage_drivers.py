#!/usr/bin/python3
"""Copy existing sources into an isolated workspace; only add deployment rules.

Original SDK sources and its build/devel spaces are never written.
"""
import hashlib
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parent.parent
SDK = ROOT.parent
SKIP = shutil.ignore_patterns('.git', '__pycache__', '*.pyc', 'cmake-build-*', 'build', 'devel', 'install', 'Log', '*.log')


def main():
    src = ROOT / 'ros_ws/src'
    licenses = ROOT / 'packaging/licenses'
    licenses.mkdir(parents=True, exist_ok=True)
    for source, target in (('ros_astra_camera', 'astra_camera'), ('livox_ros_driver2', 'livox_ros_driver2'),
                           ('hp60c_ws/src/ascamera', 'ascamera')):
        dest = src / target
        shutil.copytree(SDK / source, dest, dirs_exist_ok=True, ignore=SKIP)
        cmake = dest / 'CMakeLists.txt'
        content = cmake.read_text().split('# KOREY_DEPLOYMENT_ADDITIONS')[0]
        # Both upstream packages omit launch/config installation in ROS1.
        if target == 'astra_camera':
            additions = 'install(DIRECTORY launch DESTINATION ${CATKIN_PACKAGE_SHARE_DESTINATION})\n'
        elif target == 'ascamera':
            vendor_install = '  DESTINATION ${CATKIN_PACKAGE_LIB_DESTINATION}\n)'
            if content.count(vendor_install) != 1:
                raise RuntimeError('Unexpected HP60C library install rule')
            content = content.replace(vendor_install, '  DESTINATION ${CATKIN_PACKAGE_BIN_DESTINATION}\n)')
            additions = ('install(DIRECTORY configurationfiles DESTINATION ${CATKIN_PACKAGE_SHARE_DESTINATION})\n'
                         'set_target_properties(ascamera_node PROPERTIES INSTALL_RPATH "$ORIGIN")\n')
        else:
            additions = 'install(DIRECTORY config DESTINATION ${CATKIN_PACKAGE_SHARE_DESTINATION})\n'
        cmake.write_text(content + '\n# KOREY_DEPLOYMENT_ADDITIONS\n' + additions)
        if target == 'astra_camera':
            # dynamic_reconfigure serializes absolute cfg source paths into enum
            # description strings. Normalize only this debug metadata before codegen;
            # parameter values and driver behavior are untouched.
            for cfg in (dest / 'cfg').glob('*.cfg'):
                code = cfg.read_text()
                marker = '\nexit(gen.generate('
                normalization = '''
# Deployment metadata only: avoid embedding build-machine source paths.
from pathlib import Path as _SdkPath
for _sdk_param in gen.group.get_parameters():
    _sdk_param['srcfile'] = 'cfg/' + _SdkPath(__file__).name
    for _sdk_key, _sdk_value in _sdk_param.items():
        if isinstance(_sdk_value, str):
            _sdk_param[_sdk_key] = _sdk_value.replace(str(_SdkPath(__file__).resolve().parent), 'cfg')
for _sdk_constant in gen.constants:
    _sdk_constant['srcfile'] = 'cfg/' + _SdkPath(__file__).name
'''
                if marker not in code:
                    raise RuntimeError('Unexpected dynamic reconfigure cfg format: ' + str(cfg))
                cfg.write_text(code.replace(marker, '\n' + normalization + marker))
    files = {
        'astra-camera.txt': SDK / 'ros_astra_camera/LICENSE',
        'livox-driver.txt': SDK / 'livox_ros_driver2/LICENSE.txt',
        'livox-sdk2.txt': SDK / 'MID360S/Livox_SDK2/LICENSE.txt',
        'spdlog.txt': SDK / 'MID360S/Livox_SDK2/3rdparty/spdlog/LICENSE',
        'fmt.txt': SDK / 'MID360S/Livox_SDK2/3rdparty/spdlog/spdlog/fmt/bundled/LICENSE.rst',
        'FastCRC.txt': SDK / 'MID360S/Livox_SDK2/3rdparty/FastCRC/LICENSE.md',
    }
    for name, path in files.items():
        shutil.copy2(path, licenses / name)
    shutil.copy2(SDK / 'livox_ros_driver2/config/MID360s_config.json', ROOT / 'config/MID360s_config.json')
    libs = SDK / 'ros_astra_camera/include/openni2_redist/x64'
    manifest = {str(p.relative_to(libs)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in libs.rglob('*') if p.is_file() and p.suffix == '.so'}
    (licenses / 'openni-binaries.json').write_text(json.dumps(manifest, indent=2) + '\n')
    hp60c_libs = SDK / 'hp60c_ws/src/ascamera/libs/lib/x86_64-linux-gnu'
    manifest = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in hp60c_libs.glob('*.so')}
    (licenses / 'hp60c-binaries.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print('Staged existing Astra/Livox/HP60C sources; added install rules only to copies.')


if __name__ == '__main__':
    main()
