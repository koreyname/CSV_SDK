#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Project: korey_3DGS | Author: korey | Created: 2026-11-30 | Version: 1.0.0
# Description: ROSLaunch 图生成、数据库独占锁、bag 输入类型与旧 TF 预检。
import contextlib
import datetime
import fcntl
import os
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import yaml
from .configuration import PACKAGE


def runtime_parameter_value(c):
    # rosparam 递归展开字典时会把 core 的 '/' 当作参数命名空间；用 YAML 字符串保真。
    return yaml.safe_dump(c,allow_unicode=True)


def get_runtime_configuration():
    import rospy
    value=rospy.get_param('/korey_3dgs/runtime')
    if not isinstance(value,str):
        raise ValueError('korey_3dgs/runtime 必须是启动器生成的 YAML 字符串，请重新启动 reconstruction.launch')
    return yaml.safe_load(value)


def _include(root, name, **args):
    node = ET.SubElement(root, 'include', file=str(PACKAGE / 'launch' / name))
    for key, value in args.items():
        if type(value) is bool:
            value = str(value).lower()
        ET.SubElement(node, 'arg', name=key, value=str(value))


def build_launch(configuration, runtime_file, rviz_file=None):
    c = configuration
    root = ET.Element('launch')
    ET.SubElement(root, 'rosparam', command='load', file=str(runtime_file))
    ET.SubElement(root, 'node', pkg='korey_3dgs', type='extrinsic_tf.py', name='korey_extrinsic_tf', output='screen', required='true')
    camera = c['sensors']['camera']
    if c['system']['system']['input_mode'] == 'live':
        _include(root, 'sensors.launch', enable_camera=c['system']['sensors']['enable_camera'],
                 enable_lidar=c['system']['sensors']['enable_lidar'], camera_name=camera['namespace'],
                 device_id=camera['device_id'], uvc_index=camera['uvc_index'],
                 rgb_width=camera['rgb']['width'], rgb_height=camera['rgb']['height'], rgb_fps=camera['rgb']['fps'],
                 video_mode=camera['video_mode'], timestamp_method=camera['timestamp_method'],
                 depth_registration=camera['depth_registration'], color_depth_synchronization=camera['color_depth_synchronization'],
                 rgb_camera_info_url=camera['rgb_camera_info_url'], depth_camera_info_url=camera['depth_camera_info_url'],
                 lidar_topic=c['sensors']['topics']['lidar'], imu_topic=c['sensors']['topics']['imu'],
                 rgb_topic=c['sensors']['topics']['rgb'], camera_info_topic=c['sensors']['topics']['camera_info'],
                 depth_topic=('/'+camera['namespace'].strip('/')+'/depth_registered/hw_registered/image_rect_raw')
                    if c['sensors']['topics']['depth']=='/'+camera['namespace'].strip('/')+'/depth_registered/image_raw' else c['sensors']['topics']['depth'])
    elif not c.get('bag_report', {}).get('camera_transforms'):
        # 没有录下相机内部 TF 时，仅重放本机驱动的静态相机几何，不启动设备。
        inc = ET.SubElement(root, 'include', file='$(find astra_camera)/launch/includes/astra_frames.launch')
        ET.SubElement(inc, 'arg', name='camera', value=camera['namespace'])
    if c['system']['system']['input_mode'] == 'bag':
        converter = ET.SubElement(root, 'node', pkg='livox_ros_driver2', type='livox_custom_to_pointcloud2', name='livox_custom_to_pointcloud2', output='screen')
        ET.SubElement(converter, 'remap', attrib={'from': '/livox/lidar', 'to': c['sensors']['topics']['lidar']})
    if c['relays']:
        ET.SubElement(root, 'node', pkg='korey_3dgs', type='stamp_relay.py', name='korey_stamp_relay', output='screen', required='true')
    _include(root, c['backend'] + '.launch')
    ET.SubElement(root, 'node', pkg='korey_3dgs', type='rgbd_lidar_sync.py', name='korey_rgbd_sync', output='screen', required='true')
    _include(root, 'rtabmap.launch', rgb=c['topics']['rgb'], depth=c['topics']['depth'],
             camera_info=c['topics']['camera_info'], rgbd_image=c['rtabmap']['topics']['rgbd_image'],
             scan_cloud=c['rtabmap']['topics']['scan_cloud'] if c['system']['reconstruction']['use_lidar_cloud'] else c['interface']['scan_topic'],
             subscribe_scan_cloud=c['system']['reconstruction']['use_lidar_cloud'],
             rtabmap_viz=c['system']['visualization']['rtabmap_viz'], frame_id=c['sensors']['frames']['camera'], odom_frame_id=c['odom_frame'])
    if c['system']['visualization']['rviz']:
        ET.SubElement(root, 'node', pkg='rviz', type='rviz', name='korey_rviz', output='screen', args='-d ' + str(rviz_file or PACKAGE / 'rviz/reconstruction.rviz'))
    if c['system']['system']['input_mode'] == 'bag':
        ET.SubElement(root, 'node', pkg='korey_3dgs', type='bag_play.py', name='korey_bag_play', output='screen', required='true')
    return ET.tostring(root, encoding='unicode')


def configure_environment(c):
    for key, value in [('ROS_PACKAGE_PATH', c['backend_package']), ('CMAKE_PREFIX_PATH', c['backend_prefix']),
                       ('LD_LIBRARY_PATH', str(Path(c['backend_prefix']) / 'lib'))]:
        os.environ[key] = value + os.pathsep + os.environ.get(key, '')


def sensor_parameters(c):
    cam = c['sensors']['camera']
    ns = '/' + cam['namespace'].strip('/') + '/driver/'
    values = {ns + 'ir_mode': cam['ir_mode'], ns + 'depth_mode': c['driver']['depth_mode'],
              ns + 'color_time_offset': 0.0, ns + 'depth_time_offset': 0.0, ns + 'ir_time_offset': 0.0}
    # Livox 本地源码使用普通 NodeHandle/global 参数，不能塞进节点私有命名空间。
    values.update({'/user_config_path': c['driver']['lidar_config'], '/xfer_format': 1,
                   '/multi_topic': 0, '/data_src': 0, '/publish_freq': c['sensors']['lidar']['publish_freq'],
                   '/output_data_type': 0, '/frame_id': c['sensors']['frames']['lidar'],
                   '/imu_frame_id': c['sensors']['frames']['imu'], '/enable_lidar_bag': False, '/enable_imu_bag': False})
    return values


@contextlib.contextmanager
def database_session(path, overwrite):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # 不删除锁文件：删除会让另一个进程锁到不同 inode，破坏互斥。
    with open(str(path) + '.korey.lock', 'a+') as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ValueError('数据库正在使用/locked: {}，请关闭另一个重建实例'.format(path)) from error
        if overwrite and path.exists():
            suffix = '.backup-' + datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
            for extra in ('', '-wal', '-shm', '-journal', '.rgbd_times.csv'):
                member = Path(str(path) + extra)
                if member.exists():
                    member.rename(str(path) + suffix + extra)
        try:
            yield
        finally:
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)


def inspect_bag(c):
    import rosbag
    import rospy
    from tf.transformations import quaternion_matrix
    path = c['system']['playback']['bag_path']
    if not Path(path).is_file():
        raise ValueError('system.yaml: playback/bag_path 不存在: ' + path)
    expected = {'rgb': 'sensor_msgs/Image', 'depth': 'sensor_msgs/Image', 'camera_info': 'sensor_msgs/CameraInfo',
                'lidar': 'livox_ros_driver2/CustomMsg', 'imu': 'sensor_msgs/Imu'}
    with rosbag.Bag(path) as bag:
        available = bag.get_type_and_topic_info()[1]
        for channel, msg_type in expected.items():
            topic = c['sensors']['topics'][channel]
            if topic not in available:
                raise ValueError('bag 缺少 {}: {}；请修改 sensors.yaml/topics。bag 内话题: {}'.format(channel, topic, ', '.join(available)))
            if available[topic].msg_type != msg_type:
                raise ValueError('bag {} 类型为 {}，{} 要求 {}，不能使用丢失逐点时间的转换'.format(topic, available[topic].msg_type, c['backend'], msg_type))
        duration = bag.get_end_time() - bag.get_start_time()
        if c['system']['playback']['start'] >= duration:
            raise ValueError('system.yaml: playback/start 超出 bag 长度')
        cam = c['sensors']['camera']['namespace'].strip('/')
        allowed = {cam + suffix for suffix in ('_link', '_rgb_frame', '_rgb_optical_frame', '_depth_frame', '_depth_optical_frame')}
        camera_transforms, discarded = {}, set()
        for topic, message, stamp in bag.read_messages(topics=['/tf_static', '/tf']):
            for transform in message.transforms:
                parent, child = transform.header.frame_id.lstrip('/'), transform.child_frame_id.lstrip('/')
                if topic == '/tf_static' and parent in allowed and child in allowed:
                    q = transform.transform.rotation
                    t = transform.transform.translation
                    mat = quaternion_matrix([q.x, q.y, q.z, q.w])
                    mat[:3, 3] = [t.x, t.y, t.z]
                    entry = {'parent': parent, 'child': child, 'matrix': mat.tolist()}
                    if child in camera_transforms and (camera_transforms[child]['parent'] != parent or not np.allclose(camera_transforms[child]['matrix'], mat, atol=1e-8)):
                        raise ValueError('bag 相机静态 TF 冲突: ' + child)
                    camera_transforms[child] = entry
                else:
                    discarded.add(parent + ' -> ' + child)
        if camera_transforms and set(camera_transforms) != allowed - {cam + '_link'}:
            raise ValueError('bag 相机内部 TF 不完整，缺少 ' + str(allowed - {cam + '_link'} - set(camera_transforms)))
        samples = {}
        # 抽样首尾 header 时间，不把 bag 的接收时间当成曝光时间。
        for end_name, start in [('first', bag.get_start_time()), ('last', max(bag.get_start_time(), bag.get_end_time() - 1.0))]:
            found = {}
            for topic, message, stamp in bag.read_messages(topics=[c['sensors']['topics'][k] for k in expected], start_time=rospy.Time.from_sec(start)):
                found.setdefault(topic, message.header.stamp.to_sec())
                if len(found) == len(expected):
                    break
            samples[end_name] = found
        for moment, values in samples.items():
            if values and max(values.values()) - min(values.values()) > 2.0:
                raise ValueError('bag {} 传感器 header 时间差超过 2s，请检查时钟及传感器时间补偿，不能使用接收延迟代替标定'.format(moment))
        return {'path': path, 'duration': duration, 'topics': {t: v.msg_type for t, v in available.items()},
                'camera_transforms': list(camera_transforms.values()), 'discarded_tf': sorted(discarded), 'header_samples': samples}


def filter_tf(message, odom, lidar):
    from tf2_msgs.msg import TFMessage
    return TFMessage([t for t in message.transforms if t.header.frame_id.lstrip('/') == odom and t.child_frame_id.lstrip('/') == lidar])
