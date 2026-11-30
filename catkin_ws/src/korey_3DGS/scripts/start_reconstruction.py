#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Project: korey_3DGS | Author: korey | Created: 2026-11-30 | Version: 1.0.0
# Description: 统一配置解析、包发现、数据库保护及 ROSLaunch 生命周期管理。
import argparse
import datetime
import os
import sys
import tempfile
import time
from pathlib import Path

import yaml
from korey_3dgs.configuration import PACKAGE, load_configuration, validate_core_parameters
from korey_3dgs.runtime import build_launch, configure_environment, database_session, inspect_bag, sensor_parameters, runtime_parameter_value


def prepare(c):
    configure_environment(c)
    validate_core_parameters(c)
    if c['system']['system']['input_mode'] == 'bag':
        c['bag_report'] = inspect_bag(c)
    else:
        if not Path(c['driver']['lidar_config']).is_file():
            raise ValueError('sensors.yaml: Livox 网络 JSON 不存在 ' + c['driver']['lidar_config'])
        c['parameters'].update(sensor_parameters(c))
    return c


def rviz_configuration(c):
    from korey_3dgs.configuration import read_yaml
    result = read_yaml(PACKAGE / 'rviz/reconstruction.rviz')
    manager = result['Visualization Manager']
    manager['Global Options']['Fixed Frame'] = c['sensors']['frames']['map']
    topics = {'LiDAR map': c['interface']['map_topic'], 'Localization path': c['interface']['path_topic'],
              'RGB': c['topics']['rgb'], 'Depth': c['topics']['depth']}
    for display in manager['Displays']:
        if display['Name'] in topics:
            display['Topic'] = topics[display['Name']]
        if display['Name'] == 'LiDAR map':
            display['Enabled'] = c['system']['visualization']['show_lidar_map']
        if display['Name'] == 'RGB-D map':
            display['Enabled'] = c['system']['visualization']['show_rgbd_map']
    return result


def log_loop_closure(message):
    """仅在当前帧接受全局回环时打印；ID 是关键帧编号，不是回环计数。"""
    if message.loopClosureId > 0:
        import rospy
        rospy.loginfo('Loopdetect: refId=%d loopClosureId=%d',
                      message.refId, message.loopClosureId)


def main():
    import rospy
    import roslaunch
    parser = argparse.ArgumentParser(description='korey_3DGS 配置检查/统一启动')
    parser.add_argument('--config-file', default=str(PACKAGE / 'config/system.yaml'))
    parser.add_argument('--validate', action='store_true', help='只解析全部 YAML、bag 与 ROSLaunch，不启动节点')
    parser.add_argument('--dump', help='写出真实有效参数与生成的 launch 供审核')
    args = parser.parse_args(rospy.myargv()[1:])
    if not args.validate:
        rospy.init_node('korey_reconstruction')
        args.config_file = rospy.get_param('~config_file', args.config_file)
    c = prepare(load_configuration(args.config_file))
    if not c['extrinsics']['validation']['calibration_frame_convention_confirmed']:
        print('WARNING extrinsics.yaml: 原标定机身/光学坐标定义尚未确认；保留数值，验证方法见 docs/calibration.md', flush=True)
    if c.get('bag_report', {}).get('discarded_tf'):
        print('WARNING bag 旧 TF 已隔离: ' + ', '.join(c['bag_report']['discarded_tf']), flush=True)
    with tempfile.TemporaryDirectory(prefix='korey_3dgs_') as directory:
        root = Path(directory)
        runtime_path, launch_path, rviz_path = root / 'effective.yaml', root / 'runtime.launch', root / 'reconstruction.rviz'
        rviz_path.write_text(yaml.safe_dump(rviz_configuration(c), allow_unicode=True))
        parameters = dict(c['parameters'])
        parameters['/korey_3dgs/runtime'] = runtime_parameter_value(c)
        runtime_path.write_text(yaml.safe_dump(parameters, allow_unicode=True))
        launch_path.write_text(build_launch(c, runtime_path, rviz_path))
        # 检查 include 参数、包发现及可执行文件；没有 ROS master 也能执行。
        parsed = roslaunch.config.load_config_default([str(launch_path)], None, verbose=False,assign_machines=not args.validate)
        import roslib.packages
        for node in parsed.nodes:
            if not roslib.packages.find_node(node.package, node.type):
                raise ValueError('缺少节点 {}/{}，请按 README 编译后端并 source 工作空间'.format(node.package, node.type))
        if args.dump:
            target = Path(args.dump).expanduser()
            target.mkdir(parents=True, exist_ok=True)
            (target / 'effective.yaml').write_text(runtime_path.read_text())
            # 保证保存后的 launch 也指向保存位置。
            (target / 'reconstruction.rviz').write_text(rviz_path.read_text())
            (target / 'runtime.launch').write_text(build_launch(c, target / 'effective.yaml', target / 'reconstruction.rviz'))
        if args.validate:
            print('PASS 配置、核心参数名、Launch include 参数和可执行节点检查；backend={} profile={} nodes={}'.format(c['backend'], c['system']['reconstruction']['profile'], len(parsed.nodes)))
            return 0
        with database_session(c['database_path'], c['system']['database']['overwrite']):
            snapshot = Path(c['database_path'] + '.session-' + datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ') + '.yaml')
            snapshot.write_text(yaml.safe_dump(c, allow_unicode=True))
            rospy.loginfo('korey_3DGS backend=%s，图像时刻 TF=%s -> %s；有效配置=%s', c['backend'], c['odom_frame'], c['sensors']['frames']['camera'], snapshot)
            uuid = roslaunch.rlutil.get_or_generate_uuid(None, False)
            roslaunch.configure_logging(uuid)
            parent = roslaunch.parent.ROSLaunchParent(uuid, [str(launch_path)])
            from rtabmap_msgs.msg import Info
            # 在启动回放前订阅，避免漏掉开头的回环事件。
            loop_subscriber = rospy.Subscriber('/rtabmap/info', Info, log_loop_closure, queue_size=100)
            try:
                parent.start()
                while not rospy.is_shutdown() and not parent.pm.is_shutdown:
                    parent.spin_once()
                    time.sleep(0.05)
            finally:
                parent.shutdown()
                loop_subscriber.unregister()
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, OSError, RuntimeError) as error:
        print('ERROR korey_3DGS: ' + str(error), file=sys.stderr)
        sys.exit(1)
