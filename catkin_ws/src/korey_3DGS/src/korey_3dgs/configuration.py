#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Project: korey_3DGS | Author: korey | Created: 2026-11-30 | Version: 1.0.0
# Description: 解析统一 YAML，校验类型，按优先级映射为实际 ROS/算法参数。
import copy
import math
import os
import re
import subprocess
from pathlib import Path

import numpy as np
import yaml

from .transforms import from_entry, inverse, derive_transforms
from .schema import validate_sensors, validate_rtabmap, validate_tree

PACKAGE = Path(__file__).resolve().parents[2]
if not (PACKAGE/'config').is_dir():
    import rospkg
    PACKAGE=Path(rospkg.RosPack().get_path('korey_3dgs'))
WORK_ROOT=next((p for p in PACKAGE.parents if (p/'ROS_SDK').is_dir()),PACKAGE.parents[3])
RTAB_NS = '/rtabmap/rtabmap'


def merge(base, extra):
    result = copy.deepcopy(base)
    for key, value in extra.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def read_yaml(path):
    try:
        with open(path, encoding='utf-8') as stream:
            result = yaml.safe_load(stream)
    except (OSError, yaml.YAMLError) as error:
        raise ValueError('{}: {}'.format(path, error)) from error
    if not isinstance(result, dict):
        raise ValueError('{}: YAML 顶层必须为 mapping'.format(path))
    return result


def expand_path(value, relative):
    # $(work) 依据包所在工作空间推导，迁移项目时也可在 YAML 中填写绝对路径。
    value = str(value).replace('$(work)', str(WORK_ROOT))
    path = Path(os.path.expandvars(os.path.expanduser(value)))
    return str(path if path.is_absolute() else (Path(relative) / path).resolve())


def flatten(values, prefix=''):
    result = {}
    for key, value in values.items():
        name = prefix + '/' + str(key)
        if isinstance(value, dict):
            result.update(flatten(value, name))
        else:
            result[name] = value
    return result


def _bool(value, name):
    if type(value) is not bool:
        raise ValueError('{} 必须为 bool (true/false)，请检查 system.yaml/sensors.yaml'.format(name))


def _number(value, name, minimum=0, integer=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < minimum or (integer and type(value) is not int):
        raise ValueError('{} 必须为{}有限数值且 >= {}'.format(name, '整数' if integer else '', minimum))


def _known(extra, schema, prefix):
    if not isinstance(extra, dict):
        raise ValueError('{} 必须是 mapping'.format(prefix))
    for key, value in extra.items():
        if key not in schema:
            raise ValueError('{}: unknown/未知参数 {}'.format(prefix, key))
        if isinstance(schema[key], dict):
            _known(value, schema[key], prefix + '/' + key)


def _core_string(value):
    if type(value) is bool:
        return 'true' if value else 'false'
    return str(value)


def mode_number(width, height, fps):
    # 来自本地 Astra.cfg，不把未支持的宽高/频率伪装成生效的驱动参数。
    # 仅本机已确认枚举 640x480；其他模式从实际 cfg 读取精确编号。
    cfg = PACKAGE.parents[2] / 'ros_astra_camera/cfg/Astra.cfg'
    if cfg.exists():
        pattern = r'gen.const\("{}_{}_{}",\s*int_t,\s*(\d+)'.format(width, height, fps)
        found = re.search(pattern, cfg.read_text())
        if found:
            return int(found.group(1))
    if (width, height, fps) == (640, 480, 30):
        return 69
    raise ValueError('sensors.yaml: Astra 未确认支持 {}x{}@{} 模式'.format(width, height, fps))


def validate_backend(config, name, file, profile):
    metadata={'source','package_path','prefix_path','interface','parameters'}
    if set(config)!=metadata:
        raise ValueError('{}: 未知或缺少后端配置键 {}'.format(file,set(config)^metadata))
    interface_keys=['odom_frame','odometry_topic','path_topic','map_topic','scan_topic']+(['pose_frame'] if name=='fastlio' else ['raw_map_frame'])
    validate_tree(config['interface'],{key:str for key in interface_keys},str(file)+'/interface')
    package=Path(expand_path(config['package_path'],Path(file).parent))
    source='\n'.join(p.read_text(errors='replace') for directory in ('src','include') for p in (package/directory).rglob('*') if p.suffix in ('.cpp','.h','.hpp'))
    keys=set(re.findall(r'\bnh\.param\s*(?:<[^\n(]*>)?\(\s*"([^"\n]+)"',source))
    for label,values in [('parameters',config['parameters']),('profile',profile)]:
        unknown={key.lstrip('/') for key in flatten(values)}-keys
        if unknown:
            raise ValueError('{} / {}: unknown/未知 ROS 参数 {}'.format(file,label,', '.join(sorted(unknown))))
        forbidden=('extrinsic_T','extrinsic_R','extrinsicTrans','extrinsicRot','extrinsicRPY')
        if any(key in str(values) for key in forbidden):
            raise ValueError('外参只能修改 extrinsics.yaml，禁止在后端公共/模式配置重复定义')


def load_configuration(path):
    path = Path(path).expanduser().resolve()
    supplied = read_yaml(path)
    defaults = read_yaml(PACKAGE / 'config/system.yaml')
    _known({k: v for k, v in supplied.items() if k not in ('files', 'overrides')},
           {k: v for k, v in defaults.items() if k not in ('files', 'overrides')}, str(path))
    system = merge(defaults, supplied)
    for section in ('system', 'localization', 'reconstruction', 'sensors', 'visualization', 'database', 'playback'):
        for key, value in defaults[section].items():
            if type(value) is bool:
                _bool(system[section][key], section + '/' + key)
    if not isinstance(system['files'],dict):
        raise ValueError('system.yaml: files 必须为 mapping')
    backend = system['localization']['backend']
    if backend not in ('fastlio', 'liosam'):
        raise ValueError('system.yaml: localization/backend 必须为 fastlio 或 liosam')
    input_mode = system['system']['input_mode']
    if input_mode not in ('live', 'bag'):
        raise ValueError('system.yaml: input_mode 必须为 live 或 bag')
    if system['system']['use_sim_time'] != (input_mode == 'bag'):
        raise ValueError('system.yaml: bag 必须 use_sim_time=true，live 必须 use_sim_time=false')
    profile = system['reconstruction']['profile']
    if profile not in ('small_object', 'large_object', 'indoor_scene'):
        raise ValueError('system.yaml: 未知 reconstruction/profile ' + str(profile))
    for key in ('start', 'duration', 'startup_delay', 'drain_seconds'):
        _number(system['playback'][key], 'playback/' + key)
    _number(system['playback']['rate'], 'playback/rate', minimum=0.001)
    file_names = ('sensors', 'extrinsics', 'fastlio', 'liosam', 'rtabmap')
    unknown_files = set(system['files']) - set(file_names) - {'profiles'}
    if unknown_files:
        raise ValueError('system.yaml: files 未知文件键 ' + str(unknown_files))
    files = {n: expand_path(system['files'][n], path.parent) if n in system['files'] else str(PACKAGE / 'config' / (n + '.yaml')) for n in file_names}
    common = {n: read_yaml(f) for n, f in files.items()}
    # 兼容未声明同步输出话题的旧自定义 RTAB 配置，默认值仍只来自本包 YAML。
    common['rtabmap']=merge({'topics':read_yaml(PACKAGE/'config/rtabmap.yaml')['topics']},common['rtabmap'])
    validate_sensors(common['sensors'],files['sensors'])
    validate_rtabmap(common['rtabmap'],files['rtabmap'])
    edge_schema={'parent_frame':str,'child_frame':str,'translation':{k:float for k in ('x','y','z')},'rotation_rpy':{k:float for k in ('roll','pitch','yaw')}}
    validate_tree(common['extrinsics'],{'extrinsics':{'camera_to_lidar':edge_schema,'lidar_to_imu':edge_schema},'validation':{'calibration_frame_convention_confirmed':bool,'source':str}},files['extrinsics'])
    profiles = expand_path(system['files']['profiles'], path.parent) if 'profiles' in system['files'] else str(PACKAGE / 'config')
    profile_config = read_yaml(Path(profiles) / (profile + '.yaml'))
    if set(profile_config)-{'rtabmap','fastlio','liosam'}:
        raise ValueError('模式文件包含 unknown/未知分组: '+str(set(profile_config)-{'rtabmap','fastlio','liosam'}))
    if 'rtabmap' in profile_config:
        validate_rtabmap(profile_config['rtabmap'],'profile/'+profile,True)
    for name in ('fastlio','liosam'):
        validate_backend(common[name],name,files[name],profile_config.get(name,{}))
    schema = {'sensors': common['sensors'], 'rtabmap': common['rtabmap'],
              'fastlio': read_yaml(expand_path(common['fastlio']['source'], Path(files['fastlio']).parent)),
              'liosam': read_yaml(expand_path(common['liosam']['source'], Path(files['liosam']).parent))}
    schema['fastlio'] = merge(schema['fastlio'], common['fastlio']['parameters'])
    schema['liosam'] = merge(schema['liosam'], common['liosam']['parameters'])
    overrides = system['overrides']
    _known(overrides, schema, 'system.yaml/overrides')
    for name, keys in [('fastlio', ('extrinsic_T', 'extrinsic_R')), ('liosam', ('extrinsicTrans', 'extrinsicRot', 'extrinsicRPY'))]:
        if any(key in str(overrides.get(name, {})) for key in keys):
            raise ValueError('外参只能修改 extrinsics.yaml，禁止在 overrides 重复定义')
    sensors = merge(common['sensors'], overrides.get('sensors', {}))
    rtab = merge(merge(common['rtabmap'], profile_config.get('rtabmap', {})), overrides.get('rtabmap', {}))
    validate_sensors(sensors,'sensors.yaml + overrides')
    validate_rtabmap(rtab,'rtabmap.yaml + profile + overrides')
    algorithm = merge(schema[backend], profile_config.get(backend, {}))
    algorithm = merge(algorithm, overrides.get(backend, {}))
    frames = sensors['frames']
    if len(set(frames.values())) != len(frames):
        raise ValueError('sensors.yaml: frames 中坐标系不可重名')
    if any(not isinstance(f, str) or not f or f.startswith('/') or ' ' in f for f in frames.values()):
        raise ValueError('sensors.yaml: frame_id 必须非空且无前导 / 或空格')
    extrinsics = common['extrinsics']['extrinsics']
    for key, parent, child in [('camera_to_lidar', frames['camera'], frames['lidar']), ('lidar_to_imu', frames['lidar'], frames['imu'])]:
        if (extrinsics[key]['parent_frame'], extrinsics[key]['child_frame']) != (parent, child):
            raise ValueError('extrinsics.yaml: {} 的坐标系必须与 sensors.yaml 一致'.format(key))
    camera_lidar, lidar_imu = from_entry(extrinsics['camera_to_lidar']), from_entry(extrinsics['lidar_to_imu'])
    interface = common[backend]['interface']
    odom_frame = interface['odom_frame']
    if backend == 'fastlio' and (odom_frame != 'camera_init' or interface['pose_frame'] != 'body'):
        raise ValueError('fastlio.yaml: 本地源码固定 camera_init/body，不能仅修改配置重命名')
    if odom_frame in frames.values() or 'body' in frames.values() or 'lidar_link' in frames.values():
        raise ValueError('sensors.yaml: 传感器 frame 与后端固定 frame 冲突')
    camera = sensors['camera']
    for key in ('depth_registration', 'color_depth_synchronization'):
        _bool(camera[key], 'sensors.yaml/camera/' + key)
    if not camera['depth_registration']:
        raise ValueError('sensors.yaml: RGB-D 重建要求 depth_registration=true')
    for stream in ('rgb', 'depth'):
        for k in ('width', 'height', 'fps'):
            _number(camera[stream][k], 'camera/' + stream + '/' + k, minimum=1, integer=True)
    if camera['namespace'].strip('/') + '_link' != frames['camera']:
        raise ValueError('sensors.yaml: camera.namespace 与 camera_link 命名必须一致（Astra 驱动约定）')
    if frames['rgb_optical'] != camera['namespace'].strip('/') + '_rgb_optical_frame':
        raise ValueError('sensors.yaml: rgb_optical 必须匹配 Astra 命名空间')
    depth_mode = mode_number(**camera['depth'])
    _number(camera['ir_mode'],'camera/ir_mode',minimum=1,integer=True)
    if camera['ir_mode']>70:
        raise ValueError('sensors.yaml: ir_mode 超出本地驱动枚举1..70')
    _number(sensors['lidar']['publish_freq'], 'lidar/publish_freq', minimum=0.1)
    if isinstance(sensors['lidar']['xfer_format'],bool) or sensors['lidar']['xfer_format'] not in ('auto', 1):
        raise ValueError('sensors.yaml: 本地两个后端都要求 CustomMsg，xfer_format 必须 auto 或 1')
    topics = copy.deepcopy(sensors['topics'])
    if len(set(topics.values()))!=len(topics):
        raise ValueError('sensors.yaml: 五类传感器话题不可相同')
    _number(sensors['diagnostics']['duration'],'diagnostics/duration',minimum=.001)
    _number(sensors['diagnostics']['tf_timeout'],'diagnostics/tf_timeout')
    _number(sensors['diagnostics']['max_rgb_depth_delta'],'diagnostics/max_rgb_depth_delta',minimum=.000001)
    for key,value in sensors['diagnostics']['minimum_hz'].items():
        _number(value,'diagnostics/minimum_hz/'+key)
    for key, topic in topics.items():
        if not isinstance(topic, str) or not topic.startswith('/') or any(x.isspace() for x in topic):
            raise ValueError('sensors.yaml: topics/{} 必须是绝对 ROS 话题名'.format(key))
    for key, value in sensors['time_offsets'].items():
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError('sensors.yaml: time_offsets/{} 必须是有限秒数'.format(key))
    relays = []
    for key in ('rgb', 'depth', 'lidar', 'imu'):
        offset = sensors['time_offsets'][key]
        if offset:
            for channel in ([key, 'camera_info'] if key == 'rgb' else [key]):
                target = '/korey_3dgs/compensated/' + channel
                relays.append({'channel': channel, 'source': topics[channel], 'target': target, 'offset': offset})
                topics[channel] = target
    if input_mode == 'bag' and relays and system['playback']['timestamps_already_compensated']:
        raise ValueError('sensors.yaml: bag 已补偿时间戳，拒绝再次应用 time_offsets')
    from rosgraph.names import canonicalize_name, is_legal_name
    transport_topics=rtab['topics']
    reserved={canonicalize_name(t) for t in list(sensors['topics'].values())+list(topics.values())+[interface['scan_topic']]}
    for key,topic in transport_topics.items():
        if not topic.startswith('/') or topic=='/' or not is_legal_name(topic):
            raise ValueError('rtabmap.yaml: topics/{} 必须是有效的绝对 ROS 话题名'.format(key))
        transport_topics[key]=canonicalize_name(topic)
        if transport_topics[key] in reserved:
            raise ValueError('rtabmap.yaml: topics/{} 与传感器输入话题冲突，不能在同一话题发布不同消息类型'.format(key))
    if len(set(transport_topics.values()))!=len(transport_topics):
        raise ValueError('rtabmap.yaml: RGBDImage 与对齐点云必须使用不同的话题')
    parameters = {'/use_sim_time': system['system']['use_sim_time']}
    if backend == 'fastlio':
        imu_lidar = inverse(lidar_imu)
        algorithm['mapping']['extrinsic_T'] = imu_lidar[:3, 3].tolist()
        algorithm['mapping']['extrinsic_R'] = imu_lidar[:3, :3].reshape(-1).tolist()
        algorithm['common']['lid_topic'], algorithm['common']['imu_topic'] = topics['lidar'], topics['imu']
        if algorithm['preprocess']['lidar_type'] != 1:
            raise ValueError('fastlio.yaml: 本地 MID360S 必须 preprocess/lidar_type=1 (CustomMsg)')
        if algorithm['mapping']['extrinsic_est_en']:
            raise ValueError('fastlio.yaml: 固定外参 TF 要求 mapping/extrinsic_est_en=false')
        if algorithm['pcd_save']['pcd_save_en']:
            raise ValueError('fastlio.yaml: 自动全量 PCD 可能覆盖上游目录，请使用 export_cloud.py')
    else:
        a = algorithm['lio_sam']
        a.update({'pointCloudTopic': topics['lidar'], 'imuTopic': topics['imu'],
                  'lidarFrame': frames['lidar'], 'baselinkFrame': frames['lidar'],
                  'odometryFrame': odom_frame, 'mapFrame': interface['raw_map_frame'],
                  'loopClosureEnableFlag': system['localization']['liosam_loop_closure'],
                  'extrinsicTrans': lidar_imu[:3, 3].tolist(),
                  'extrinsicRot': lidar_imu[:3, :3].reshape(-1).tolist(),
                  'extrinsicRPY': lidar_imu[:3, :3].reshape(-1).tolist()})
        if a['sensor'] != 'livox' or a['imuType'] != 0:
            raise ValueError('liosam.yaml: 当前集成要求 Livox 内置六轴 IMU (sensor=livox, imuType=0)')
        if a['savePCD']:
            raise ValueError('liosam.yaml: 上游 savePCD 会删除目标目录，集成要求 false；请使用 export_cloud.py')
    parameters.update(flatten(algorithm))
    reconstruction = system['reconstruction']
    if not reconstruction['enable_loop_closure']:
        rtab['core']['Rtabmap/LoopThr'] = 1.0
    if not reconstruction['enable_graph_optimization']:
        rtab['core']['Optimizer/Iterations'] = 0
    rtab['core']['RGBD/NeighborLinkRefining'] = reconstruction['enable_neighbor_refining']
    rtab['core']['Grid/Sensor'] = 2 if reconstruction['use_lidar_cloud'] else 1
    if (rtab['core']['RGBD/ProximityBySpace'] or rtab['core']['RGBD/ProximityByTime']) and not reconstruction['enable_loop_closure']:
        raise ValueError('rtabmap.yaml: 启用 Proximity 回环需要 system.yaml enable_loop_closure=true')
    if rtab['core']['Reg/Force3DoF']:
        raise ValueError('rtabmap.yaml: 本项目需要完整六自由度，Reg/Force3DoF 必须 false')
    if rtab['core']['Reg/Strategy'] in (1, 2) and not reconstruction['use_lidar_cloud']:
        raise ValueError('rtabmap.yaml: ICP 配准需要 use_lidar_cloud=true，不能静默回退')
    for group in ('ros', 'online'):
        for key, value in rtab[group].items():
            if type(common['rtabmap'][group].get(key)) is bool:
                _bool(value, 'rtabmap.yaml/' + key)
    for key in ('topic_queue_size', 'sync_queue_size'):
        _number(rtab['ros'][key], key, minimum=1, integer=True)
    for key in ('Mem/ImagePreDecimation', 'Mem/ImagePostDecimation', 'Grid/DepthDecimation'):
        _number(rtab['core'][key], key, minimum=1, integer=True)
    _number(rtab['core']['Grid/CellSize'], 'Grid/CellSize', minimum=0.000001)
    for key in ('Grid/RangeMin', 'Grid/RangeMax', 'RGBD/LinearUpdate', 'RGBD/AngularUpdate', 'Rtabmap/DetectionRate'):
        _number(rtab['core'][key], key)
    db_path = expand_path(system['database']['path'], path.parent)
    if not db_path.endswith('.db'):
        raise ValueError('system.yaml: database/path 必须以 .db 结尾')
    input_sync={'approx':rtab['ros']['approx_sync'],'max_interval':rtab['ros']['approx_sync_max_interval']}
    _number(input_sync['max_interval'],'rtabmap.yaml/approx_sync_max_interval',minimum=0.000001)
    rtab['ros'].update({'frame_id': frames['camera'], 'odom_frame_id': odom_frame,
                        'map_frame_id': frames['map'], 'database_path': db_path,
                        'publish_tf': reconstruction['enable_graph_optimization'],
                        'subscribe_scan_cloud': reconstruction['use_lidar_cloud']})
    # 由本包近似同步真实 RGB/Depth/Info，固定记录实际输入配对；RTAB 只订阅组合包。
    rtab['ros'].update(subscribe_depth=False,subscribe_rgb=False,subscribe_rgbd=True)
    if reconstruction['use_lidar_cloud']:
        # 同步节点把 RGB-D 包与运动补偿后的扫描都标记为真实 RGB 时刻，RTAB 使用精确同步。
        rtab['ros'].update(subscribe_depth=False, subscribe_rgb=False, subscribe_rgbd=True, approx_sync=False)
    for group in ('ros', 'online'):
        parameters.update({RTAB_NS + '/' + key: value for key, value in rtab[group].items()})
    parameters.update({RTAB_NS + '/' + key: _core_string(value) for key, value in rtab['core'].items()})
    transforms = derive_transforms(extrinsics, backend, frames)
    if not reconstruction['enable_graph_optimization']:
        transforms.append({'parent': frames['map'], 'child': odom_frame, 'matrix': np.eye(4).tolist()})
    if input_mode == 'bag' and not system['playback']['bag_path']:
        raise ValueError('system.yaml: bag 模式必须填写 playback/bag_path')
    if system['playback']['bag_path']:
        system['playback']['bag_path'] = expand_path(system['playback']['bag_path'], path.parent)
    driver = {'xfer_format': 1, 'depth_mode': depth_mode,
              'lidar_config': expand_path(sensors['lidar']['config'], Path(files['sensors']).parent)}
    return {'config_file': str(path), 'files': files, 'system': system, 'backend': backend,
            'sensors': sensors, 'rtabmap': rtab, 'driver': driver, 'interface': interface,
            'topics': topics, 'relays': relays, 'odom_frame': odom_frame, 'transforms': transforms,
            'input_sync':input_sync,
            'parameters': parameters, 'database_path': db_path, 'extrinsics': common['extrinsics'],
            'backend_package': expand_path(common[backend]['package_path'], Path(files[backend]).parent),
            'backend_prefix': expand_path(common[backend]['prefix_path'], Path(files[backend]).parent)}


def validate_core_parameters(configuration):
    completed = subprocess.run(['rtabmap-export', '--params'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, check=True)
    available = set(re.findall(r'^Param: ([^\s=]+)', completed.stdout, re.MULTILINE))
    unknown = set(configuration['rtabmap']['core']) - available
    if unknown:
        raise ValueError('rtabmap.yaml: 安装版本不支持核心参数 ' + ', '.join(sorted(unknown)))
    return len(configuration['rtabmap']['core'])
