#!/usr/bin/env python3

import argparse
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np

TYPES = {
    1: 'i1', 2: 'u1',
    3: 'i2', 4: 'u2',
    5: 'i4', 6: 'u4',
    7: 'f4', 8: 'f8'
}


def decode(msg):
    if msg._type in (
        'livox_ros_driver/CustomMsg',
        'livox_ros_driver2/CustomMsg'
    ):
        a = np.fromiter(
            (v for p in msg.points
             for v in (p.x, p.y, p.z, p.reflectivity)),
            dtype='<f4',
            count=4 * len(msg.points)
        ).reshape(-1, 4)

    elif msg._type == 'sensor_msgs/PointCloud2':
        fields = {f.name: f for f in msg.fields}
        if not all(k in fields for k in ('x', 'y', 'z')):
            raise ValueError('Missing XYZ fields')

        names = ['x', 'y', 'z']
        strength = next(
            (k for k in ('intensity', 'reflectivity')
             if k in fields), None
        )
        if strength:
            names.append(strength)

        endian = '>' if msg.is_bigendian else '<'
        dt = np.dtype({'names': names,
                       'formats': [endian + TYPES[fields[k].datatype] for k in names],
                       'offsets': [fields[k].offset for k in names],
                       'itemsize': msg.point_step})
        a = np.zeros((msg.width * msg.height, 4), dtype='<f4')
        if len(a):
            view = np.ndarray((msg.height, msg.width), dtype=dt, buffer=msg.data,
                              strides=(msg.row_step, msg.point_step))
            for i, k in enumerate(names):
                a[:, i] = view[k].reshape(-1)
    else:
        raise ValueError('Unsupported message type: ' + msg._type)
    return a


def filtered(a, min_range, max_range):
    mask = np.isfinite(a[:, :3]).all(axis=1)
    if min_range is not None or max_range is not None:
        r2 = np.einsum('ij,ij->i', a[:, :3], a[:, :3])
        if min_range is not None:
            mask &= r2 >= min_range ** 2
        if max_range is not None:
            mask &= r2 <= max_range ** 2
    a = a[mask]
    a[~np.isfinite(a[:, 3]), 3] = 0
    return a


def header(fmt, n):
    if fmt == 'pcd':
        return ('# .PCD v0.7 - Point Cloud Data file format\nVERSION 0.7\n'
                'FIELDS x y z intensity\nSIZE 4 4 4 4\nTYPE F F F F\n'
                'COUNT 1 1 1 1\nWIDTH %d\nHEIGHT 1\n'
                'VIEWPOINT 0 0 0 1 0 0 0\nPOINTS %d\nDATA binary\n' % (n, n)).encode('ascii')
    return ('ply\nformat binary_little_endian 1.0\nelement vertex %d\n'
            'property float x\nproperty float y\nproperty float z\n'
            'property float intensity\nend_header\n' % n).encode('ascii')


def write_frame(path, a, fmt):
    with path.open('xb') as f:
        f.write(header(fmt, len(a)))
        f.write(a.tobytes(order='C'))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('bag', type=Path, help='input ROS1 .bag file')
    p.add_argument('output', type=Path, help='output .pcd/.ply file, or directory with --split')
    p.add_argument('--topic', default='/livox/lidar')
    p.add_argument('--format', choices=('pcd', 'ply'), help='defaults to output suffix, or pcd with --split')
    p.add_argument('--split', action='store_true', help='export one file per message')
    p.add_argument('--start', type=float, default=0, help='start seconds relative to bag start')
    p.add_argument('--duration', type=float, help='duration in seconds after --start')
    p.add_argument('--min-range', type=float, default=0.0, help='minimum radius in meters')
    p.add_argument('--max-range', type=float, help='maximum radius in meters')
    args = p.parse_args()
    if args.start < 0 or (args.duration is not None and args.duration <= 0):
        p.error('start must be >= 0 and duration > 0')
    if args.min_range < 0 or (args.max_range is not None and args.max_range < args.min_range):
        p.error('invalid range bounds')
    fmt = args.format or ('pcd' if args.split else args.output.suffix.lower().lstrip('.'))
    if fmt not in ('pcd', 'ply') or (not args.split and args.output.suffix.lower() != '.' + fmt):
        p.error('output filename must end in .pcd or .ply, matching --format')
    if not args.bag.is_file():
        p.error('input bag does not exist')
    if args.split:
        args.output.mkdir(parents=True, exist_ok=True)
        if any(args.output.iterdir()):
            p.error('split output directory must be empty')
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        if args.output.exists():
            p.error('output already exists; choose a new path')
        print('WARNING: raw coordinates will be merged without motion compensation. '
              'Use --split if the sensor moved, or export a registered map topic.')

    try:
        import rosbag
        import rospy
    except ImportError as e:
        sys.exit('ROS1 Python modules unavailable. Run: source /opt/ros/noetic/setup.bash\n' + str(e))

    frames = total = 0
    frame_ids = set()
    # Store only one scan in RAM; spool binary records for the final header count.
    with rosbag.Bag(str(args.bag), 'r') as bag, tempfile.TemporaryFile(dir=str(args.output.parent)) as raw:
        info = bag.get_type_and_topic_info().topics
        if args.topic not in info:
            sys.exit('Topic not found: %s\nAvailable: %s' % (args.topic, ', '.join(sorted(info))))
        print('Topic: %s (%s)' % (args.topic, info[args.topic].msg_type))
        begin = bag.get_start_time() + args.start
        end = begin + args.duration if args.duration is not None else None
        for _, msg, t in bag.read_messages(topics=[args.topic], start_time=rospy.Time.from_sec(begin),
                                           end_time=rospy.Time.from_sec(end) if end is not None else None):
            if hasattr(msg, 'header'):
                frame_ids.add(msg.header.frame_id)
            if not args.split and len(frame_ids) > 1:
                sys.exit('Different frame_id values detected; use --split or transform the clouds first.')
            a = filtered(decode(msg), args.min_range, args.max_range)
            frames += 1
            total += len(a)
            if args.split:
                stamp = msg.header.stamp if hasattr(msg, 'header') else t
                path = args.output / ('%06d_%d_%09d.%s' % (frames, stamp.secs, stamp.nsecs, fmt))
                write_frame(path, a, fmt)
            else:
                raw.write(a.tobytes(order='C'))
            if frames % 100 == 0:
                print('Frames: %d, points: %d' % (frames, total), flush=True)
        if total == 0:
            sys.exit('No valid points in selected time/range.')
        if not args.split:
            raw.seek(0)
            with args.output.open('xb') as f:
                f.write(header(fmt, total))
                shutil.copyfileobj(raw, f, length=1024 * 1024)
    print('Done: %d frames, %d points -> %s' % (frames, total, args.output))
    print('Source frame_id(s): ' + ', '.join(sorted(frame_ids)))


if __name__ == '__main__':
    main()
