"""Validated, atomic per-user configuration; defaults stay in the install tree."""
import copy
import ipaddress
import math
import os
from pathlib import Path
from urllib.parse import urlparse

import yaml

from .camera_profiles import CAMERA_MODELS, camera_defaults

ROOT = Path(__file__).resolve().parent.parent


def merge(base, overlay):
    result = copy.deepcopy(base)
    for key, value in overlay.items():
        if isinstance(result.get(key), dict) and isinstance(value, dict):
            result[key] = merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def validate(config):
    if not isinstance(config.get('camera'), dict):
        raise ValueError('相机配置应为映射')
    model = config['camera'].setdefault('model', 'astra_pro_plus')
    if model not in CAMERA_MODELS:
        raise ValueError('不支持的相机型号：' + str(model))
    fps = config['camera'].setdefault('fps', 30)
    if type(fps) is not int or not 1 <= fps <= 120:
        raise ValueError('相机请求帧率必须是 1～120 的整数，实际输出取决于设备')
    profiles = config.setdefault('camera_profiles', {})
    if not isinstance(profiles, dict) or any(k not in CAMERA_MODELS or not isinstance(v, dict) for k, v in profiles.items()):
        raise ValueError('相机配置列表无效')
    uri = urlparse(config['ros']['master_uri'])
    if uri.scheme != 'http' or not uri.hostname or not uri.port or uri.username:
        raise ValueError('ROS Master 地址应为 http://主机:端口')
    if not 1 <= uri.port <= 65535 or uri.path not in ('', '/'):
        raise ValueError('ROS Master 地址或端口无效')
    for section, keys in {
        'camera': ('expected_frequency', 'connection_timeout', 'message_timeout'),
        'lidar': ('expected_frequency', 'expected_imu_frequency', 'connection_timeout', 'message_timeout'),
        'monitor': ('window_seconds', 'refresh_hz', 'minimum_messages'),
        'ros': ('startup_timeout',),
        'visualization': ('point_size', 'conversion_timeout'),
    }.items():
        for key in keys:
            val = float(config[section][key])
            if not math.isfinite(val) or val <= 0:
                raise ValueError('%s.%s 必须是有限正数' % (section, key))
    if not 2 <= config['monitor']['refresh_hz'] <= 5:
        raise ValueError('界面刷新频率应为 2～5 Hz')
    if int(config['monitor']['minimum_messages']) < 3:
        raise ValueError('至少连续接收 3 条有效消息才判定连接')
    if config['lidar']['xfer_format'] not in (0, 1):
        raise ValueError('xfer_format 只支持 0 或 1')
    low, high = (float(config['visualization'][k]) for k in ('depth_min', 'depth_max'))
    if not math.isfinite(low) or not math.isfinite(high) or not 0 <= low < high:
        raise ValueError('深度范围应满足 0 ≤ 最小值 < 最大值')
    for key in ('host_ip', 'lidar_ip'):
        ipaddress.IPv4Address(config['lidar'][key])
    import re
    for section, keys in {'camera': ('rgb_topic', 'depth_topic', 'rgb_info_topic', 'depth_info_topic'),
                          'lidar': ('lidar_topic', 'imu_topic'),
                          'visualization': ('pointcloud_topic',)}.items():
        for key in keys:
            if not re.fullmatch(r'/[A-Za-z][A-Za-z0-9_/]*', config[section][key]):
                raise ValueError('话题必须使用有效绝对 ROS 名称：' + key)
    if config['visualization']['pointcloud_topic'] in (config['lidar']['lidar_topic'], config['lidar']['imu_topic']):
        raise ValueError('可视化输出不能覆盖原始雷达或 IMU 话题')
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*', config['camera']['namespace']):
        raise ValueError('相机命名空间仅支持单层有效 ROS 名称')
    for key in ('auto_start_master',):
        if not isinstance(config['ros'][key], bool):
            raise ValueError(key + ' 应为布尔值')
    if not isinstance(config['camera']['depth_registration'], bool):
        raise ValueError('depth_registration 应为布尔值')
    return config


class ConfigManager:
    def __init__(self, path=None, master_uri=None):
        self.defaults = yaml.safe_load((ROOT / 'config/sdk_config.yaml').read_text())
        self.path = Path(path) if path else Path(os.environ.get('XDG_CONFIG_HOME', str(Path.home() / '.config'))) / 'korey-ros-sdk/settings.yaml'
        self.warning = ''
        self.data = copy.deepcopy(self.defaults)
        if self.path.exists():
            try:
                overlay = yaml.safe_load(self.path.read_text())
                if not isinstance(overlay, dict):
                    raise ValueError('YAML 根节点应为映射')
                base = copy.deepcopy(self.defaults)
                if isinstance(overlay.get('camera'), dict):
                    model = overlay['camera'].get('model', 'astra_pro_plus')
                    base['camera'] = camera_defaults(base['camera'], model)
                self.data = validate(merge(base, overlay))
            except (ValueError, TypeError, KeyError, yaml.YAMLError) as exc:
                self.warning = '用户配置无效，已保留原文件并使用默认值：' + str(exc)
        if master_uri:
            self.data['ros']['master_uri'] = master_uri
        validate(self.data)

    def save(self, data):
        validate(data)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix('.yaml.tmp')
        temporary.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False))
        temporary.replace(self.path)
        self.data = copy.deepcopy(data)

    def camera_selection(self, model, data=None):
        result = copy.deepcopy(self.data if data is None else data)
        current = result['camera']
        profiles = result.setdefault('camera_profiles', {})
        profiles[current.get('model', 'astra_pro_plus')] = copy.deepcopy(current)
        result['camera'] = merge(camera_defaults(self.defaults['camera'], model), profiles.get(model, {}))
        result['camera']['model'] = model
        result['camera']['name'] = CAMERA_MODELS[model]['name']
        return validate(result)

    @staticmethod
    def resolve(value):
        path = Path(os.path.expandvars(str(value))).expanduser()
        return path if path.is_absolute() else ROOT / path
