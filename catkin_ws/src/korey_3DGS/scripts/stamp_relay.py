#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Project: korey_3DGS | Author: korey | Created: 2026-11-30 | Version: 1.0.0
# Description: 单层时间补偿，保留采样间隔和 Livox 逐点 offset_time。
import copy
import rospy
from sensor_msgs.msg import Image, CameraInfo, Imu
from livox_ros_driver2.msg import CustomMsg
from korey_3dgs.runtime import get_runtime_configuration


def shift_message(message, offset):
    result = copy.copy(message)
    result.header = copy.copy(message.header)
    result.header.stamp = message.header.stamp + rospy.Duration.from_sec(offset)
    if hasattr(message, 'timebase'):
        result.timebase = message.timebase + int(round(offset * 1e9))
        if result.timebase < 0:
            raise ValueError('sensors.yaml: lidar 时间补偿导致 timebase 为负')
    return result


def main():
    rospy.init_node('korey_stamp_relay')
    types = {'rgb': Image, 'depth': Image, 'camera_info': CameraInfo, 'imu': Imu, 'lidar': CustomMsg}
    subscribers = []
    for spec in get_runtime_configuration()['relays']:
        msg_type = types[spec['channel']]
        publisher = rospy.Publisher(spec['target'], msg_type, queue_size=30)

        def callback(message, target=publisher, offset=spec['offset']):
            target.publish(shift_message(message, offset))

        subscribers.append(rospy.Subscriber(spec['source'], msg_type, callback, queue_size=30, buff_size=2**24))
    rospy.spin()


if __name__ == '__main__':
    main()
