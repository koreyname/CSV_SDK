#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Project: korey_3DGS | Author: korey | Created: 2026-11-30 | Version: 1.0.0
# Description: T_A_B 刚体矩阵、完整求逆及两种定位后端的静态 TF 派生。
import math
import numpy as np


def matrix(translation, rpy):
    roll, pitch, yaw = [float(x) for x in rpy]
    cr, sr, cp, sp, cy, sy = math.cos(roll), math.sin(roll), math.cos(pitch), math.sin(pitch), math.cos(yaw), math.sin(yaw)
    result = np.eye(4)
    result[:3, :3] = [[cy*cp, cy*sp*sr-sy*cr, cy*sp*cr+sy*sr],
                     [sy*cp, sy*sp*sr+cy*cr, sy*sp*cr-cy*sr], [-sp, cp*sr, cp*cr]]
    result[:3, 3] = translation
    if not np.isfinite(result).all():
        raise ValueError('extrinsics.yaml: 外参必须为有限数值')
    return result


def inverse(transform):
    result = np.eye(4)
    result[:3, :3] = transform[:3, :3].T
    result[:3, 3] = -result[:3, :3] @ transform[:3, 3]
    return result


def from_entry(entry):
    return matrix([entry['translation'][k] for k in ('x', 'y', 'z')],
                  [entry['rotation_rpy'][k] for k in ('roll', 'pitch', 'yaw')])


def derive_transforms(extrinsics, backend, frames):
    camera_lidar = from_entry(extrinsics['camera_to_lidar'])
    lidar_imu = from_entry(extrinsics['lidar_to_imu'])
    if backend == 'fastlio':
        # body 是 IMU，挂接相机后再沿原始安装方向连到 LiDAR/IMU。
        edges = [('body', frames['camera'], inverse(lidar_imu) @ inverse(camera_lidar)),
                 (frames['camera'], frames['lidar'], camera_lidar),
                 (frames['lidar'], frames['imu'], lidar_imu)]
    else:
        # LIO-SAM 已直接发布 odom -> livox_frame，无需 Odometry 转换。
        edges = [(frames['lidar'], frames['camera'], inverse(camera_lidar)),
                 (frames['lidar'], frames['imu'], lidar_imu)]
    return [{'parent': p, 'child': c, 'matrix': t.tolist()} for p, c, t in edges]
