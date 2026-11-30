#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Project: korey_3DGS | Author: korey | Created: 2026-11-30 | Version: 1.0.0
# Description: 静态依赖/外参检查及实时话题、TF、图像时刻、建图状态诊断。
import argparse
import json
import sys
from pathlib import Path
from korey_3dgs.configuration import PACKAGE, load_configuration, validate_core_parameters
from korey_3dgs.diagnostics import collect_runtime, extrinsic_report
from korey_3dgs.runtime import configure_environment, get_runtime_configuration


def main():
    import rospy
    parser = argparse.ArgumentParser(description='korey_3DGS 自动诊断；PASS/WARNING/ERROR；默认检查运行中系统')
    parser.add_argument('--config-file', default=str(PACKAGE / 'config/system.yaml'))
    parser.add_argument('--static', action='store_true', help='不连接 master，检查配置、外参及依赖')
    parser.add_argument('--duration', type=float, help='观测墙钟秒数，默认 sensors.yaml/diagnostics/duration')
    parser.add_argument('--json', help='将诊断记录写入 JSON')
    args = parser.parse_args(rospy.myargv()[1:])
    c = load_configuration(args.config_file)
    if not args.static:
        import rosgraph
        try:
            rosgraph.Master('/korey_system_check').getPid()
        except Exception as error:
            raise ValueError('ROS master 不可用，启动系统或使用 --static: '+str(error)) from error
        rospy.init_node('korey_system_check', anonymous=True)
        if rospy.has_param('/korey_3dgs/runtime'):
            c = get_runtime_configuration()
    configure_environment(c)
    results = [{'status': 'PASS', 'item': '统一 YAML/核心参数名称', 'detail': '{} 项核心参数可用'.format(validate_core_parameters(c))},
               {'status': 'PASS', 'item': '外参矩阵和方向', 'detail': extrinsic_report(c)}]
    import rospkg
    packages = ['rospy', 'tf2_ros', 'rosbag', 'rtabmap_slam', 'rtabmap_msgs', 'astra_camera', 'livox_ros_driver2', 'fast_lio' if c['backend']=='fastlio' else 'lio_sam']
    rospack = rospkg.RosPack()
    for package in packages:
        try:
            location = rospack.get_path(package)
            results.append({'status': 'PASS', 'item': 'dependency ' + package, 'detail': location})
        except rospkg.ResourceNotFound:
            results.append({'status': 'ERROR', 'item': 'dependency ' + package, 'detail': '未发现功能包；请检查 YAML 后端路径及 README 编译步骤'})
    if not c['extrinsics']['validation']['calibration_frame_convention_confirmed']:
        results.append({'status': 'WARNING', 'item': '外参原始坐标约定', 'detail': '尚未找到证明此标定为 camera_link 的原始记录；z>0 符合上方安装，但 y=0.0768m 需实测验证，见 docs/calibration.md'})
    if not args.static:
        duration = args.duration if args.duration is not None else c['sensors']['diagnostics']['duration']
        if duration <= 0:
            raise ValueError('--duration 必须 >0')
        results.extend(collect_runtime(c, duration))
    for item in results:
        print('{} {}: {}'.format(item['status'], item['item'], json.dumps(item['detail'], ensure_ascii=False)))
    if args.json:
        Path(args.json).write_text(json.dumps(results, indent=2, ensure_ascii=False))
    return 1 if any(x['status']=='ERROR' for x in results) else 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as error:
        print('ERROR check_system: {}；请检查 system.yaml 及 ROS master'.format(error), file=sys.stderr)
        sys.exit(1)
