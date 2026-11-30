#!/usr/bin/env python3
# Project: korey_3DGS | Author: korey | Created: 2026-11-30 | Version: 1.0.0
# Description: 独立于用户 YAML 的配置键/类型校验；核心类型来自已安装 RTAB-Map 头文件。
import functools
import math
import re
import shutil
from pathlib import Path


def validate_tree(value, schema, path, partial=False):
    if isinstance(schema, dict):
        if not isinstance(value, dict):
            raise ValueError(path + ' 必须为 mapping')
        unknown=set(value)-set(schema)
        if unknown:
            raise ValueError(path + ' unknown/未知参数: ' + ', '.join(sorted(unknown)))
        if not partial and set(schema)-set(value):
            raise ValueError(path + ' 缺少参数: ' + ', '.join(sorted(set(schema)-set(value))))
        for key,item in value.items():
            validate_tree(item,schema[key],path+'/'+key,partial)
    elif schema is float:
        if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):
            raise ValueError(path + ' 必须为有限数值')
    elif type(value) is not schema:
        raise ValueError(path + ' 必须为 ' + schema.__name__)


@functools.lru_cache(maxsize=1)
def core_schema():
    prefix=Path(shutil.which('rtabmap-export') or '/opt/ros/noetic/bin/rtabmap-export').resolve().parents[1]
    headers=list((prefix/'include').glob('rtabmap-*/rtabmap/core/Parameters.h'))
    if not headers:
        raise ValueError('缺少已安装 RTAB-Map Parameters.h，无法核实核心参数数据类型')
    text=headers[0].read_text()
    types={'bool':bool,'int':int,'unsigned int':int,'float':float,'double':float}
    result={group+'/'+name:types[kind] for group,name,kind in re.findall(r'RTABMAP_PARAM\(\s*(\w+)\s*,\s*(\w+)\s*,\s*(unsigned int|bool|int|float|double)\s*,',text)}
    result.update({group+'/'+name:str for group,name in re.findall(r'RTABMAP_PARAM_STR\(\s*(\w+)\s*,\s*(\w+)\s*,',text)})
    return result


ROS_SCHEMA={'subscribe_depth':bool,'subscribe_rgb':bool,'subscribe_stereo':bool,'subscribe_rgbd':bool,
            'subscribe_odom_info':bool,'approx_sync':bool,'approx_sync_max_interval':float,
            'topic_queue_size':int,'sync_queue_size':int,'wait_for_transform':bool,'wait_for_transform_duration':float,
            'odom_tf_linear_variance':float,'odom_tf_angular_variance':float}
ONLINE_SCHEMA={'cloud_output_voxelized':bool,'cloud_subtract_filtering':bool,'cloud_subtract_filtering_min_neighbors':int,
               'map_filter_radius':float,'map_filter_angle':float,'map_always_update':bool,'latch':bool}
EXPORT_SCHEMA={'min_range':float,'max_range':float,'decimation':int,'voxel':float,'noise_radius':float,'noise_k':int,'optimization':int,'images':bool}
RTAB_TOPIC_SCHEMA={'rgbd_image':str,'scan_cloud':str}
SENSOR_SCHEMA={
    'camera':{'namespace':str,'device_id':str,'uvc_index':int,'rgb':{'width':int,'height':int,'fps':int},
              'depth':{'width':int,'height':int,'fps':int},'ir_mode':int,'depth_registration':bool,
              'color_depth_synchronization':bool,'rgb_camera_info_url':str,'depth_camera_info_url':str,
              'video_mode':str,'timestamp_method':str},
    'lidar':{'config':str,'publish_freq':float,'xfer_format':object},
    'frames':{key:str for key in ('camera','lidar','imu','rgb_optical','map')},
    'topics':{key:str for key in ('lidar','imu','rgb','depth','camera_info')},
    'time_offsets':{key:float for key in ('rgb','depth','lidar','imu')},
    'diagnostics':{'duration':float,'minimum_hz':{key:float for key in ('rgb','depth','camera_info','lidar','imu','odometry')},
                   'max_rgb_depth_delta':float,'tf_timeout':float}}


def validate_sensors(value,path,partial=False):
    schema=dict(SENSOR_SCHEMA)
    schema['lidar']=dict(schema['lidar'])
    # xfer_format 允许 auto 字符串或数字1，其余情况由语义校验拒绝。
    schema['lidar']['xfer_format']=type(value.get('lidar',{}).get('xfer_format','auto'))
    validate_tree(value,schema,path,partial)


def validate_rtabmap(value,path,partial=False):
    validate_tree(value,{'topics':RTAB_TOPIC_SCHEMA,'ros':ROS_SCHEMA,'online':ONLINE_SCHEMA,'export':EXPORT_SCHEMA,'core':core_schema()},path,True)
    if not partial:
        for key,schema in [('topics',RTAB_TOPIC_SCHEMA),('ros',ROS_SCHEMA),('online',ONLINE_SCHEMA),('export',EXPORT_SCHEMA)]:
            validate_tree(value.get(key),schema,path+'/'+key,False)
