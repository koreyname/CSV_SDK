#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Project: korey_3DGS | Author: korey | Created: 2026-11-30 | Version: 1.0.0
# Description: 已安装 rtabmap-export 接口、彩色 PLY/PCD 及 ID 对应的相机数据清单。
import json
import csv
import math
from pathlib import Path
import numpy as np
from .transforms import inverse


def export_command(settings, database, directory, name, raw=False):
    command = ['rtabmap-export', '--poses_camera', '--poses_format', '11', '--opt', '3' if raw else str(settings['optimization']), '--output', name, '--output_dir', str(directory)]
    if not raw:
        command += ['--cloud']
        if settings['images']:
            command += ['--images_id']
        for key in ('min_range', 'max_range', 'decimation', 'voxel', 'noise_radius', 'noise_k'):
            command += ['--' + key, str(settings[key])]
    return command + [str(database)]


def read_poses(path):
    from tf.transformations import quaternion_matrix
    result = {}
    for line in Path(path).read_text().splitlines():
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        fields = line.split()
        if len(fields) != 9:
            raise ValueError('位姿格式必须为 --poses_format 11: ' + str(path))
        stamp, x, y, z, qx, qy, qz, qw = map(float, fields[:8])
        if not all(math.isfinite(v) for v in (stamp, x, y, z, qx, qy, qz, qw)):
            raise ValueError('位姿包含非有限值: ' + line)
        mat = quaternion_matrix([qx, qy, qz, qw])
        mat[:3, 3] = [x, y, z]
        node_id = int(fields[8])
        if node_id in result:
            raise ValueError('重复节点 ID: ' + str(node_id))
        result[node_id] = {'stamp': stamp, 'T_world_camera': mat.tolist(), 'T_camera_world': inverse(mat).tolist()}
    return result


def ply_to_pcd(ply_path, pcd_path):
    # PCD 导出只转换容器，不改变坐标/颜色/点数；不依赖额外安装 Open3D/PCL Python。
    types = {'float': 'f4', 'float32': 'f4', 'double': 'f8', 'float64': 'f8', 'uchar': 'u1', 'uint8': 'u1',
             'char': 'i1', 'int8': 'i1', 'ushort': 'u2', 'uint16': 'u2', 'short': 'i2', 'int16': 'i2',
             'uint': 'u4', 'uint32': 'u4', 'int': 'i4', 'int32': 'i4'}
    properties, count, fmt, vertex = [], 0, '', False
    with open(ply_path, 'rb') as source:
        if source.readline().strip() != b'ply':
            raise ValueError('不是 PLY 文件: ' + str(ply_path))
        while True:
            raw_line = source.readline()
            if not raw_line:
                raise ValueError('PLY 头部缺少 end_header')
            line = raw_line.decode('ascii').strip().split()
            if not line:
                continue
            if line[0] == 'end_header':
                break
            if line[0] == 'format':
                fmt = line[1]
            if line[:2] == ['element', 'vertex']:
                count, vertex = int(line[2]), True
            elif line[0] == 'element':
                vertex = False
            elif line[0] == 'property' and vertex:
                if line[1] not in types:
                    raise ValueError('不支持的 PLY 顶点属性: ' + ' '.join(line))
                properties.append((line[2], types[line[1]]))
        if count <= 0:
            raise ValueError('PLY 没有有效点')
        names = {p[0] for p in properties}
        if not {'x', 'y', 'z', 'red', 'green', 'blue'} <= names:
            raise ValueError('PLY 缺少 RGB 或坐标字段，不能声称导出了彩色点云')
        if fmt not in ('binary_little_endian', 'binary_big_endian', 'ascii'):
            raise ValueError('不支持的 PLY 格式: ' + fmt)
        endian = '>' if fmt == 'binary_big_endian' else '<'
        dtype = np.dtype([(name, endian + typ) for name, typ in properties])
        with open(pcd_path, 'xb') as target:
            target.write(('# .PCD v0.7 - korey_3DGS; Author korey; Created 2026-11-30; Version 1.0.0\nVERSION 0.7\nFIELDS x y z rgb\nSIZE 4 4 4 4\nTYPE F F F U\nCOUNT 1 1 1 1\nWIDTH {}\nHEIGHT 1\nVIEWPOINT 0 0 0 1 0 0 0\nPOINTS {}\nDATA binary\n'.format(count, count)).encode())
            remaining = count
            while remaining:
                n = min(remaining, 65536)
                if fmt == 'ascii':
                    rows = [tuple(map(float, source.readline().decode().split())) for _ in range(n)]
                    points = np.array(rows, dtype=dtype)
                else:
                    points = np.fromfile(source, dtype=dtype, count=n)
                if points.size != n:
                    raise ValueError('PLY 数据截断')
                out = np.empty(n, dtype=[('x', '<f4'), ('y', '<f4'), ('z', '<f4'), ('rgb', '<u4')])
                for axis in ('x', 'y', 'z'):
                    out[axis] = points[axis]
                out['rgb'] = (points['red'].astype('u4') << 16) | (points['green'].astype('u4') << 8) | points['blue'].astype('u4')
                target.write(out.tobytes())
                remaining -= n
    return count


def create_manifest(directory, configuration):
    directory = Path(directory)
    optimized = read_poses(directory / 'map_camera_poses.txt')
    raw = read_poses(directory / 'raw_camera_poses.txt')
    frames = []
    for node_id, pose in sorted(optimized.items()):
        if node_id <= 0:
            continue
        image, depth, calibration = 'map_rgb/{}.jpg'.format(node_id), 'map_depth/{}.png'.format(node_id), 'map_calib/{}.yaml'.format(node_id)
        if not (directory / image).exists():
            continue
        if node_id not in raw or abs(raw[node_id]['stamp'] - pose['stamp']) > 1e-6:
            raise ValueError('节点 {} 的原始/优化位姿时间戳不一致'.format(node_id))
        if not (directory / depth).exists() or not (directory / calibration).exists():
            raise ValueError('节点 {} 缺少对应深度或内参'.format(node_id))
        frames.append({'id': node_id, 'timestamp': pose['stamp'], 'rgb': image, 'depth': depth,
                       'calibration': calibration, 'optimized': pose, 'raw': raw[node_id]})
    if configuration['rtabmap']['export']['images'] and not frames:
        raise ValueError('没有一一对应的 RGB/Depth/Calibration/相机位姿，不能生成 3DGS 数据清单')
    result = {'project': 'korey_3DGS', 'author': 'korey', 'created': '2026-11-30', 'version': '1.0.0',
              'description': 'RGB-D 关键帧与原始/优化光学相机轨迹；不是 3DGS 训练结果',
              'convention': 'T_world_camera: optical Camera-to-World; T_camera_world: World-to-Camera; column vectors; meters',
              'depth_units': 'uint16 PNG millimeters (official rtabmap-export converts float depth); 0=invalid',
              'image_source': '数据库关键帧；RGB JPEG 会再次编码。完整无损原始 RGB/浮点 Depth 请用 --source-bag',
              'extrinsics': configuration['extrinsics'], 'frames': frames}
    (directory / 'dataset.json').write_text(json.dumps(result, indent=2, ensure_ascii=False))
    return result


def extract_source_images(directory, manifest, c, bag_path):
    """按实际 header stamp 匹配原始 bag；保存无损 PNG/浮点 NPY，不猜测 pose 对应。"""
    import rosbag
    import cv2
    from cv_bridge import CvBridge
    directory = Path(directory)
    output = directory / 'source'
    output.mkdir()
    bridge = CvBridge()
    topics = c['sensors']['topics']
    offsets = c['sensors']['time_offsets']
    ledger=Path(c['database_path']+'.rgbd_times.csv')
    if not ledger.is_file():
        raise ValueError('缺少实际 RGB-D 同步时间记录 {}；旧数据库不能靠最近时间猜测原始深度配对，请用本项目重新录制'.format(ledger))
    rows=set()
    with ledger.open() as stream:
        for row in csv.reader(stream):
            if len(row)!=4:
                raise ValueError('同步时间记录必须包含 RGB/Depth/CameraInfo/Scan 四列纳秒时间')
            rows.add(tuple(map(int,row)))
    reverse = {topics[key]: key for key in ('rgb','depth','camera_info')}
    selected = {key: {} for key in reverse.values()}
    for frame in manifest['frames']:
        frame['source'] = {}
        candidates=[row for row in rows if abs(row[0]-round(frame['timestamp']*1e9))<=2000]
        if len(candidates)!=1:
            raise ValueError('节点 {} 的实际同步配对缺失或多义，拒绝猜测'.format(frame['id']))
        for index,key in enumerate(('rgb','depth','camera_info')):
            stamp_ns=candidates[0][index]
            selected[key].setdefault(stamp_ns,[]).append(frame)
            frame['source'][key+'_timestamp']=stamp_ns/1e9
    with rosbag.Bag(str(bag_path)) as bag:
        for topic, message, stamp in bag.read_messages(topics=list(reverse)):
            key = reverse[topic]
            corrected_ns=message.header.stamp.to_nsec()+round(offsets['rgb' if key=='camera_info' else key]*1e9)
            for frame in selected[key].pop(corrected_ns, []):
                name = '{}_{}'.format(frame['id'], key)
                if key == 'camera_info':
                    path = output / (name + '.json')
                    path.write_text(json.dumps({'K': list(message.K), 'P': list(message.P), 'D': list(message.D), 'R': list(message.R), 'width': message.width, 'height': message.height, 'frame_id': message.header.frame_id}))
                else:
                    image = bridge.imgmsg_to_cv2(message, desired_encoding='bgr8' if key == 'rgb' else 'passthrough')
                    path = output / (name + ('.npy' if image.dtype.kind=='f' else '.png'))
                    if path.suffix == '.npy':
                        np.save(str(path), image)
                    elif not cv2.imwrite(str(path), image):
                        raise ValueError('写图像失败: ' + str(path))
                frame['source'][key] = str(path.relative_to(directory))
            if not any(selected[key] for key in selected):
                break
    if any(selected[key] for key in selected):
        raise ValueError('source bag 部分匹配图像无法读取')
    manifest['source_bag'] = str(bag_path)
    (directory / 'dataset.json').write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
