#!/usr/bin/env python3
# Project: korey_3DGS | Author: korey | Created: 2026-11-30 | Version: 1.0.0
# Description: 保留点云字段，将去畸变扫描从扫描时刻变换到 RGB 曝光时刻。
import copy
import numpy as np


def transform_cloud(cloud, transform, stamp, frame_id):
    fields = {field.name: field for field in cloud.fields}
    names, formats, offsets = [], [], []
    endian = '>' if cloud.is_bigendian else '<'
    for axis in ('x', 'y', 'z'):
        field = fields[axis]
        if field.datatype not in (7, 8) or field.count != 1:
            raise ValueError('去畸变点云 xyz 必须为单个 float32/float64')
        names.append(axis)
        formats.append(endian + ('f4' if field.datatype==7 else 'f8'))
        offsets.append(field.offset)
    dtype = np.dtype({'names': names, 'formats': formats, 'offsets': offsets, 'itemsize': cloud.point_step})
    data = bytearray(cloud.data)
    points = np.ndarray((cloud.height, cloud.width), dtype=dtype, buffer=data, strides=(cloud.row_step, cloud.point_step))
    xyz = np.stack([points[axis] for axis in names], axis=-1)
    moved = xyz @ np.asarray(transform)[:3, :3].T + np.asarray(transform)[:3, 3]
    for index, axis in enumerate(names):
        points[axis] = moved[..., index]
    result = copy.copy(cloud)
    result.header = copy.copy(cloud.header)
    result.header.stamp, result.header.frame_id = stamp, frame_id
    result.data = bytes(data)
    return result
