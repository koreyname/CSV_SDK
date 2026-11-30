#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Project: korey_3DGS | Author: korey | Created: 2026-11-30 | Version: 1.0.0
# Description: 从一致性数据库快照导出彩色 PLY/PCD、图像、内参和两种相机轨迹。
import argparse
import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path
from korey_3dgs.configuration import PACKAGE, load_configuration, read_yaml
from korey_3dgs.exporting import export_command, ply_to_pcd, create_manifest, extract_source_images
from korey_3dgs.runtime import database_session


def main():
    parser = argparse.ArgumentParser(description='korey_3DGS 彩色点云及后续 3DGS 关键帧数据导出。所有采样/滤波参数从 YAML 读取。')
    parser.add_argument('--config-file', help='系统 YAML；不指定时优先使用数据库对应的 session 快照')
    parser.add_argument('--database', help='覆盖输入数据库路径，默认 system.yaml/database/path')
    parser.add_argument('--output', required=True, help='必须是尚不存在的输出目录，防止覆盖')
    parser.add_argument('--format', choices=['ply', 'pcd', 'both'], default='both')
    parser.add_argument('--source-bag', help='按 header stamp 提取无损原始 RGB/Depth/CameraInfo，与导出位姿逐帧配对')
    args = parser.parse_args()
    c = load_configuration(args.config_file or PACKAGE / 'config/system.yaml')
    database = Path(args.database or c['database_path']).expanduser().resolve()
    if not database.is_file():
        raise ValueError('数据库不存在: ' + str(database))
    snapshots = sorted(database.parent.glob(database.name + '.session-*.yaml'))
    if args.config_file is None and snapshots:
        c = read_yaml(snapshots[-1])
    c['database_path']=str(database)
    settings = c['rtabmap']['export']
    for key in ('min_range', 'max_range', 'voxel', 'noise_radius'):
        if isinstance(settings[key], bool) or not isinstance(settings[key], (int, float)) or not 0 <= settings[key] < float('inf'):
            raise ValueError('rtabmap.yaml/export/{} 必须为非负有限数值'.format(key))
    for key in ('decimation', 'noise_k'):
        if type(settings[key]) is not int or settings[key] < 1:
            raise ValueError('rtabmap.yaml/export/{} 必须为正整数'.format(key))
    if settings['optimization'] not in (0, 1, 2, 3):
        raise ValueError('rtabmap.yaml/export/optimization 必须 0/1/2/3')
    output = Path(args.output).expanduser().resolve()
    output.mkdir(parents=True, exist_ok=False)
    with database_session(database, False), tempfile.TemporaryDirectory(prefix='korey_export_') as directory:
        snapshot = Path(directory) / 'snapshot.db'
        # SQLite backup API 得到事务一致的副本，官方导出工具只接触副本。
        with sqlite3.connect(database.as_uri() + '?mode=ro', uri=True) as source, sqlite3.connect(str(snapshot)) as target:
            source.backup(target)
        for raw in (False, True):
            command = export_command(settings, snapshot, output, 'raw' if raw else 'map', raw=raw)
            with open(output / ('raw_export.log' if raw else 'map_export.log'), 'w') as log:
                subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, check=True)
        ply = output / 'map_cloud.ply' # 0.21.13 --output map 的原生点云文件名
        if not ply.is_file():
            raise ValueError('RTAB-Map 未生成彩色 PLY，查看 ' + str(output / 'map_export.log'))
        points = None
        if args.format in ('pcd', 'both'):
            points = ply_to_pcd(ply, output / 'map.pcd')
        manifest = create_manifest(output, c)
        if args.source_bag:
            extract_source_images(output, manifest, c, Path(args.source_bag).expanduser())
        (output / 'export_settings.json').write_text(json.dumps(settings, indent=2))
        # 即使选择 pcd 也保留原生 PLY 作为可审计的原始导出，避免自动删除产物。
        print('PASS 彩色点云导出: {}；PCD 点数={}；配对关键帧={}'.format(output, points, len(manifest['frames'])))
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, OSError, subprocess.CalledProcessError, sqlite3.Error) as error:
        print('ERROR export_cloud: {}；请检查 rtabmap.yaml/export、数据库及导出日志'.format(error), file=sys.stderr)
        sys.exit(1)
