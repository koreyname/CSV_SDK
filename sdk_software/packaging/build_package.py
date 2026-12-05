#!/usr/bin/python3
"""Package an actual catkin install space and derive ELF runtime dependencies.

Follows the separate install-space / dpkg-shlibdeps workflow audited in packcing.
All staging and artifacts stay inside sdk_software; no privileged installation.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

import yaml

ROOT = Path(__file__).resolve().parent.parent
PREFIX = Path('/opt/korey-ros-sdk')


def copy(source, target):
    if source.is_dir():
        shutil.copytree(source, target, symlinks=True,
                        ignore=shutil.ignore_patterns('__pycache__', '*.pyc'), dirs_exist_ok=True)
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)


def main():
    control_text = (ROOT / 'packaging/DEBIAN/control').read_text()
    version = re.search(r'^Version: (.+)$', control_text, re.M)[1].strip()
    if yaml.safe_load((ROOT / 'config/sdk_config.yaml').read_text())['application']['version'] != version:
        raise RuntimeError('Application version does not match DEB control version')
    dist = ROOT / 'dist'
    dist.mkdir(exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix='deb-stage-', dir=ROOT / 'build'))
    try:
        app = stage / str(PREFIX).lstrip('/')
        for name in ('core', 'gui', 'config', 'docs'):
            copy(ROOT / name, app / name)
        for name in ('README.md', 'CHANGELOG.md'):
            copy(ROOT / name, app / name)
        for name in ('run.sh', 'check_environment.sh', 'initialize_ros_source.sh'):
            copy(ROOT / 'scripts' / name, app / 'scripts' / name)
        copy(ROOT / 'tests/simulate_sensors.py', app / 'tests/simulate_sensors.py')
        install = app / 'ros_ws/install'
        copy(ROOT / 'ros_ws/install', install)
        # Use the relocatable install tree, never a devel tree. Rewrite CMake/pkgconfig
        # metadata to the target prefix; catkin setup itself determines its current path.
        replacements = {
            str(ROOT / 'ros_ws/install'): str(PREFIX / 'ros_ws/install'),
            str(ROOT / 'ros_ws/devel'): str(PREFIX / 'ros_ws/install'),
            str(ROOT / 'ros_ws/src/astra_camera'): str(PREFIX / 'ros_ws/install/share/astra_camera'),
            str(ROOT / 'ros_ws/src/ascamera'): str(PREFIX / 'ros_ws/install/share/ascamera'),
            str(ROOT / 'ros_ws/src/livox_ros_driver2'): str(PREFIX / 'ros_ws/install/share/livox_ros_driver2'),
            str(ROOT / 'ros_ws/src/sdk_cloud_converter'): str(PREFIX / 'ros_ws/install/share/sdk_cloud_converter'),
        }
        elf = []
        for path in install.rglob('*'):
            if path.is_symlink():
                if ROOT in path.resolve().parents:
                    raise RuntimeError('安装树中含指向开发目录的链接：' + str(path))
                continue
            if not path.is_file():
                continue
            blob = path.read_bytes()
            if blob.startswith(b'\x7fELF'):
                elf.append(path)
                subprocess.run(['strip', '--strip-unneeded', str(path)], check=True)
            elif b'\x00' not in blob:
                content = blob.decode('utf-8')
                for source, target in replacements.items():
                    content = content.replace(source, target)
                path.write_text(content)
        copy(ROOT / 'packaging/icons/korey-ros-sdk.svg', app / 'packaging/icons/korey-ros-sdk.svg')
        copy(ROOT / 'packaging/icons/korey-ros-sdk.svg', stage / 'usr/share/icons/hicolor/scalable/apps/korey-ros-sdk.svg')
        copy(ROOT / 'packaging/desktop/korey-ros-sdk.desktop', stage / 'usr/share/applications/korey-ros-sdk.desktop')
        copy(ROOT / 'packaging/60-korey-ros-sdk.rules', stage / 'lib/udev/rules.d/60-korey-ros-sdk.rules')
        copy(ROOT / 'packaging/licenses', stage / 'usr/share/doc/korey-ros-sdk/licenses')
        copy(ROOT / 'docs/THIRD_PARTY.md', stage / 'usr/share/doc/korey-ros-sdk/copyright')
        binary = stage / 'usr/bin/korey-ros-sdk'
        binary.parent.mkdir(parents=True, exist_ok=True)
        binary.write_text('#!/bin/sh\nexec /opt/korey-ros-sdk/scripts/run.sh "$@"\n')
        binary.chmod(0o755)
        copy(ROOT / 'packaging/DEBIAN', stage / 'DEBIAN')
        for name in ('postinst', 'postrm'):
            (stage / 'DEBIAN' / name).chmod(0o755)
        for path in (app / 'scripts').glob('*.sh'):
            path.chmod(0o755)
        # Derive actual shared library dependencies instead of assuming the source
        # manifests describe the transitive dependencies of the compiled binaries.
        debian = stage / 'debian'
        debian.mkdir()
        (debian / 'control').write_text('Source: korey-ros-sdk\nSection: science\nPriority: optional\nMaintainer: korey <korey@example.com>\n\nPackage: korey-ros-sdk\nArchitecture: amd64\nDescription: sensor manager\n')
        command = ['dpkg-shlibdeps', '--ignore-missing-info', '-O', '-l' + str(install / 'lib'),
                   '-l' + str(install / 'lib/ascamera'),
                   '-l/opt/ros/noetic/lib'] + ['-e' + str(path) for path in elf]
        result = subprocess.run(command, cwd=stage, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        (ROOT / 'build/shlibdeps.log').write_text(result.stdout + result.stderr)
        if result.returncode:
            raise RuntimeError('dpkg-shlibdeps 失败，请检查 build/shlibdeps.log')
        automatic = result.stdout.partition('shlibs:Depends=')[2].strip()
        if not automatic:
            raise RuntimeError('没有生成 ELF 依赖')
        control = stage / 'DEBIAN/control'
        content = control.read_text()
        content = re.sub(r'^Depends: (.+)$', lambda m: m[0] + ', ' + automatic, content, flags=re.M)
        installed_size = sum(p.stat().st_size for p in stage.rglob('*') if p.is_file()) // 1024
        control.write_text(content + 'Installed-Size: %d\n' % installed_size)
        shutil.rmtree(debian)
        for path in stage.rglob('*'):
            if path.is_file() and not path.is_symlink():
                os.chmod(path, 0o755 if os.access(path, os.X_OK) else 0o644)
        # Audit runtime text and binaries for the original workstation prefix.
        contamination = []
        for path in app.rglob('*'):
            if path.is_file() and str(ROOT.parent).encode() in path.read_bytes():
                contamination.append(str(path.relative_to(app)))
        if contamination:
            raise RuntimeError('检测到开发目录残留：' + ', '.join(contamination[:20]))
        md5s = []
        for path in sorted(stage.rglob('*')):
            if path.is_file() and not path.is_symlink() and 'DEBIAN' not in path.relative_to(stage).parts:
                md5s.append(hashlib.md5(path.read_bytes()).hexdigest() + '  ' + str(path.relative_to(stage)))
        (stage / 'DEBIAN/md5sums').write_text('\n'.join(md5s) + '\n')
        package = dist / ('korey-ros-sdk_' + version + '_amd64.deb')
        subprocess.run(['dpkg-deb', '--root-owner-group', '--build', str(stage), str(package)], check=True)
        dependencies = [d.strip() for d in re.search(r'^Depends: (.+)$', control.read_text(), re.M)[1].split(',')]
        versions = {}
        for name in sorted(set(re.split(r'\s|\|', d)[0] for d in dependencies)):
            query = subprocess.run(['dpkg-query', '-W', '-f=${Version}', name], text=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            versions[name] = query.stdout if query.returncode == 0 else None
        (dist / 'dependencies.json').write_text(json.dumps({'version': version, 'build_system': 'Ubuntu 20.04 amd64',
            'depends': dependencies, 'installed_versions': versions}, indent=2, ensure_ascii=False) + '\n')
        digest = hashlib.sha256(package.read_bytes()).hexdigest()
        (dist / 'SHA256SUMS').write_text(digest + '  ' + package.name + '\n')
        print('%s (%.1f MiB) SHA256 %s' % (package, package.stat().st_size / 1024**2, digest))
    finally:
        shutil.rmtree(stage)


if __name__ == '__main__':
    main()
