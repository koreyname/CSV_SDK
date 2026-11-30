#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Project: korey_3DGS | Author: korey | Created: 2026-11-30 | Version: 1.0.0
# Description: 带 clock 的受控 bag 回放；不播放旧定位结果、旧安装外参或其他 TF。
import signal
import subprocess
import time
import rospy
from korey_3dgs.runtime import get_runtime_configuration


def main():
    rospy.init_node('korey_bag_play')
    c = get_runtime_configuration()
    playback = c['system']['playback']
    command = ['rosbag', 'play', '--clock', '--rate', str(playback['rate']), '--delay', str(playback['startup_delay']),
               '--start', str(playback['start'])]
    if playback['duration']:
        command += ['--duration', str(playback['duration'])]
    if playback['pause']:
        command += ['--pause']
    command += [playback['bag_path'], '--topics'] + sorted(set(c['sensors']['topics'].values()))
    rospy.loginfo('bag 仅回放传感器；旧 TF 已预检过滤，使用 /clock')
    process = subprocess.Popen(command)

    def stop():
        if process.poll() is None:
            process.send_signal(signal.SIGINT)
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.terminate()

    rospy.on_shutdown(stop)
    while process.poll() is None and not rospy.is_shutdown():
        time.sleep(0.1)
    if rospy.is_shutdown():
        return
    if process.returncode:
        raise RuntimeError('rosbag play 失败，退出码 {}'.format(process.returncode))
    rospy.loginfo('bag 回放完毕，等待 %.1fs 处理剩余队列', playback['drain_seconds'])
    end = time.monotonic() + playback['drain_seconds']
    while time.monotonic() < end and not rospy.is_shutdown():
        time.sleep(0.1)
    if not playback['shutdown_on_finish']:
        rospy.loginfo('地图保持可视化；Ctrl+C 正常关闭并保存数据库')
        rospy.spin()


if __name__ == '__main__':
    main()
