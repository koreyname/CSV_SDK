#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Project: korey_3DGS | Author: korey | Created: 2026-11-30 | Version: 1.0.0
# Description: TF 拓扑与真实消息时间诊断；输出结构化 PASS/WARNING/ERROR。
import collections
import threading
import time
import re
import sqlite3
import subprocess
import tempfile
from pathlib import Path
import numpy as np
from .transforms import from_entry, inverse


def topology_errors(edges):
    errors = []
    parents = {}
    for child, entries in edges.items():
        sources = {e[0] for e in entries}
        if len(sources) > 1:
            errors.append('{} 存在多个父节点: {}'.format(child, sorted(sources)))
        if len({(e[1], e[2]) for e in entries}) > 1:
            errors.append('{} 存在重复 TF 发布者/静动态冲突: {}'.format(child, sorted(entries)))
        parents[child] = sources
    for frame in parents:
        stack = [(frame, set())]
        while stack:
            current, visited = stack.pop()
            if current in visited:
                errors.append('TF 环路涉及 ' + current)
                break
            stack.extend((p, visited | {current}) for p in parents.get(current, set()))
    return sorted(set(errors))


def extrinsic_report(c):
    camera_lidar = from_entry(c['extrinsics']['extrinsics']['camera_to_lidar'])
    lidar_imu = from_entry(c['extrinsics']['extrinsics']['lidar_to_imu'])
    result = {'T_camera_lidar': camera_lidar.tolist(), 'T_lidar_camera': inverse(camera_lidar).tolist(),
              'T_imu_camera': (inverse(lidar_imu) @ inverse(camera_lidar)).tolist(),
              'lidar_position_in_camera_m': camera_lidar[:3, 3].tolist(),
              'orthogonality_error': float(np.linalg.norm(camera_lidar[:3, :3].T @ camera_lidar[:3, :3] - np.eye(3))),
              'determinant': float(np.linalg.det(camera_lidar[:3, :3])),
              'convention': 'T_A_B: B -> A; camera_link 为机身坐标系，非 optical_frame'}
    return result


def database_parameters(database):
    with tempfile.TemporaryDirectory(prefix='korey_parameter_check_') as directory:
        snapshot = Path(directory) / 'parameters.db'
        with sqlite3.connect(Path(database).as_uri() + '?mode=ro', uri=True, timeout=2) as source, sqlite3.connect(str(snapshot)) as target:
            source.backup(target)
        result = subprocess.run(['rtabmap-export','--params',str(snapshot)],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,check=True,timeout=15)
        return {key.replace('\\','/'):value.strip() for key,value in re.findall(r'^([^\s=]+)\s*=\s*(.*)$',result.stdout,re.MULTILINE)}


def coverage_status(covered,total):
    return 'PASS' if total>0 and covered==total else 'ERROR'


def collect_runtime(c, duration):
    import rospy
    import rosnode
    import tf2_ros
    import rostopic
    from tf2_msgs.msg import TFMessage
    from sensor_msgs.msg import Image, CameraInfo, Imu, PointCloud2
    from nav_msgs.msg import Odometry
    from rtabmap_msgs.msg import Info, MapData
    records = collections.defaultdict(lambda: collections.deque(maxlen=10000))
    details, edges, lock = {}, collections.defaultdict(set), threading.Lock()
    tf_buffer = tf2_ros.Buffer(cache_time=rospy.Duration(120))
    listener = tf2_ros.TransformListener(tf_buffer)
    specs = {key: (topic, Image if key in ('rgb', 'depth') else CameraInfo if key == 'camera_info' else Imu if key == 'imu' else rostopic.get_topic_class(topic)[0]) for key, topic in c['topics'].items()}
    specs.update({'odometry': (c['interface']['odometry_topic'], Odometry),
                  'rtabmap_info': ('/rtabmap/info', Info), 'map_data': ('/rtabmap/mapData', MapData),
                  'cloud': ('/rtabmap/cloud_map', PointCloud2)})
    subscribers = []

    def callback(message, channel):
        with lock:
            records[channel].append((message.header.stamp.to_sec(), time.monotonic()))
            meta = {'frame_id': message.header.frame_id}
            if channel in ('rgb', 'depth', 'camera_info'):
                meta.update(width=message.width, height=message.height)
            if channel in ('rgb', 'depth'):
                meta['encoding'] = message.encoding
            if channel == 'camera_info':
                meta['K'] = list(message.K)
            if channel == 'cloud':
                meta['points'] = message.width * message.height
                meta['fields'] = [x.name for x in message.fields]
            if channel == 'map_data':
                meta['nodes'] = len(message.graph.posesId)
            if channel == 'rtabmap_info':
                meta['ref_id'] = message.refId
            if channel == 'depth' and message.encoding in ('16UC1', '32FC1'):
                data = np.frombuffer(message.data, dtype=('>u2' if message.is_bigendian else '<u2') if message.encoding == '16UC1' else ('>f4' if message.is_bigendian else '<f4'))
                data = data[np.isfinite(data) & (data > 0)]
                meta['units'] = 'mm' if message.encoding == '16UC1' else 'm'
                if data.size:
                    meta['median_depth_m'] = float(np.median(data)) * (0.001 if message.encoding == '16UC1' else 1)
            details[channel] = meta

    def tf_callback(message, kind):
        authority = message._connection_header.get('callerid', '?')
        with lock:
            for t in message.transforms:
                edges[t.child_frame_id.lstrip('/')].add((t.header.frame_id.lstrip('/'), authority, kind))

    # 先让 TF listener 建立历史，再开始采集图像；否则诊断自身启动边界会制造外推假警。
    warm_end=time.monotonic()+c['sensors']['diagnostics']['tf_timeout']
    while time.monotonic()<warm_end and not rospy.is_shutdown():
        time.sleep(.01)
    for channel, (topic, msg_type) in specs.items():
        if msg_type:
            subscribers.append(rospy.Subscriber(topic, msg_type, callback, callback_args=channel, queue_size=5, buff_size=2**24))
    for topic, kind in [('/tf', 'dynamic'), ('/tf_static', 'static')]:
        subscribers.append(rospy.Subscriber(topic, TFMessage, tf_callback, callback_args=kind, queue_size=100))
    deadline = time.monotonic() + duration
    while time.monotonic() < deadline and not rospy.is_shutdown():
        time.sleep(.05)
    for subscriber in subscribers:
        subscriber.unregister()
    output = []
    tf_coverage={}

    def add(status, item, detail):
        output.append({'status': status, 'item': item, 'detail': detail})

    nodes = rosnode.get_node_names()
    add('PASS' if '/rtabmap/rtabmap' in nodes else 'ERROR', 'ROS nodes', nodes)
    published = dict(rospy.get_published_topics())
    expected_types = {'lidar': 'livox_ros_driver2/CustomMsg', 'imu': 'sensor_msgs/Imu', 'rgb': 'sensor_msgs/Image', 'depth': 'sensor_msgs/Image', 'camera_info': 'sensor_msgs/CameraInfo'}
    for channel, (topic, msg_type) in specs.items():
        points = list(records[channel])
        if not points:
            add('ERROR', channel, '未收到消息: ' + topic)
            continue
        header_hz = (len(points)-1)/(points[-1][0]-points[0][0]) if len(points)>1 and points[-1][0]>points[0][0] else 0.0
        wall_hz = (len(points)-1)/(points[-1][1]-points[0][1]) if len(points)>1 and points[-1][1]>points[0][1] else 0.0
        minimum = c['sensors']['diagnostics']['minimum_hz'].get(channel, 0)
        details[channel].update(header_hz=header_hz, wall_hz=wall_hz, messages=len(points), header_range=[points[0][0], points[-1][0]], topic=topic, message_type=published.get(topic))
        correct = channel not in expected_types or published.get(topic) == expected_types[channel]
        add('PASS' if correct and header_hz >= minimum else 'WARNING' if correct else 'ERROR', channel, details[channel])
    info = details.get('camera_info', {})
    intrinsics = info.get('K', [0]*9)
    add('PASS' if intrinsics[0]>0 and intrinsics[4]>0 else 'ERROR', 'CameraInfo 内参', info)
    depth = details.get('depth', {})
    add('PASS' if depth.get('encoding') in ('16UC1', '32FC1') else 'ERROR', '深度编码及单位', depth)
    rgb_details = details.get('rgb', {})
    registered = depth.get('frame_id', '').lstrip('/') == c['sensors']['frames']['rgb_optical'] and depth.get('width') == rgb_details.get('width') and depth.get('height') == rgb_details.get('height')
    add('PASS' if registered else 'ERROR', 'RGB/配准深度坐标系及尺寸', {'rgb': rgb_details.get('frame_id'), 'depth': depth.get('frame_id')})
    for channel in ('rgb', 'depth'):
        stamps = [r[0] for r in records[channel]]
        failed = []
        for stamp in stamps:
            try:
                if stamp <= 0:
                    raise ValueError('图像 stamp=0')
                tf_buffer.lookup_transform(c['odom_frame'], c['sensors']['frames']['camera'], rospy.Time.from_sec(stamp), rospy.Duration(0))
            except Exception as error:
                failed.append({'stamp': stamp, 'error': str(error)})
        # 使用墙钟限制总重试预算；暂停 /clock 不能让诊断阻塞。
        retry_end=time.monotonic()+c['sensors']['diagnostics']['tf_timeout']
        while failed and time.monotonic()<retry_end and not rospy.is_shutdown():
            time.sleep(.01)
            still_failed=[]
            for item in failed:
                try:
                    if item['stamp']<=0:
                        raise ValueError('图像 stamp=0')
                    tf_buffer.lookup_transform(c['odom_frame'],c['sensors']['frames']['camera'],rospy.Time.from_sec(item['stamp']),rospy.Duration(0))
                except Exception as error:
                    still_failed.append({'stamp':item['stamp'],'error':str(error)})
            failed=still_failed
        add('PASS' if stamps and not failed else 'ERROR', channel + ' 历史图像时刻 TF', {'checked': len(stamps), 'failed': len(failed), 'examples': failed[:3]})
        tf_coverage[channel]=(len(stamps)-len(failed),len(stamps))
    rgb = np.array([r[0] for r in records['rgb']])
    dep = np.array([r[0] for r in records['depth']])
    if rgb.size and dep.size:
        delta = np.array([np.min(np.abs(dep-t)) for t in rgb if dep[0] <= t <= dep[-1]])
        maximum = float(delta.max()) if delta.size else float('inf')
        add('PASS' if maximum <= c['sensors']['diagnostics']['max_rgb_depth_delta'] else 'WARNING', 'RGB-Depth 最近采样时间差', {'max_seconds': maximum})
    odometry = [r[0] for r in records['odometry']]
    if odometry and rgb.size:
        covered,total=tf_coverage['rgb']
        add(coverage_status(covered,total), '定位与图像时间覆盖', {'covered': covered, 'total': total, 'observed_odometry': [min(odometry), max(odometry)], 'images': [float(rgb.min()), float(rgb.max())], 'note':'覆盖依据真实历史TF查询，任何未覆盖帧都会报错，包括初始化/监听窗口边界'})
    problems = topology_errors(edges)
    add('ERROR' if problems else 'PASS', 'TF 多父节点/重复发布/环路', problems or '观测窗口内未发现冲突')
    differences = []
    for key, value in c['parameters'].items():
        actual = rospy.get_param(key, None)
        if actual != value:
            differences.append({'parameter': key, 'expected': value, 'actual': actual})
    add('ERROR' if differences else 'PASS', 'YAML 参数加载值', differences or '所有映射参数与参数服务器一致；核心消费值另检查数据库记录')
    try:
        consumed = database_parameters(c['database_path'])
        mismatches = {key: [str(value).lower() if type(value) is bool else str(value), consumed.get(key)] for key, value in c['rtabmap']['core'].items() if consumed.get(key) != (str(value).lower() if type(value) is bool else str(value))}
        add('WARNING' if mismatches else 'PASS', 'RTAB-Map 核心数据库记录', mismatches or '{} 项一致；该记录可能在正常关机时才写全'.format(len(c['rtabmap']['core'])))
    except Exception as error:
        add('WARNING', 'RTAB-Map 核心数据库记录', '本版没有 get_parameters 服务；尚未保存完整参数，结合启动日志与关机数据库核对: ' + str(error))
    return output
