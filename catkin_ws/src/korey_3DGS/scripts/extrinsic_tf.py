#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Project: korey_3DGS | Author: korey | Created: 2026-11-30 | Version: 1.0.0
# Description: 发布唯一外参静态 TF，并隔离 LIO-SAM 冲突的 identity map->odom。
import numpy as np
import rospy
import tf2_ros
from geometry_msgs.msg import TransformStamped
from tf2_msgs.msg import TFMessage
from tf.transformations import quaternion_from_matrix
from korey_3dgs.runtime import filter_tf, get_runtime_configuration


def main():
    rospy.init_node('korey_extrinsic_tf')
    c = get_runtime_configuration()
    entries = c['transforms'] + c.get('bag_report', {}).get('camera_transforms', [])
    messages = []
    for entry in entries:
        t = TransformStamped()
        t.header.stamp = rospy.Time.now()
        t.header.frame_id, t.child_frame_id = entry['parent'], entry['child']
        mat = np.array(entry['matrix'])
        q = quaternion_from_matrix(mat)
        t.transform.translation.x, t.transform.translation.y, t.transform.translation.z = mat[:3, 3]
        t.transform.rotation.x, t.transform.rotation.y, t.transform.rotation.z, t.transform.rotation.w = q
        messages.append(t)
    broadcaster = tf2_ros.StaticTransformBroadcaster()
    broadcaster.sendTransform(messages)
    if c['backend'] == 'liosam':
        publisher = rospy.Publisher('/tf', TFMessage, queue_size=100)

        def relay(message):
            filtered = filter_tf(message, c['odom_frame'], c['sensors']['frames']['lidar'])
            if filtered.transforms:
                publisher.publish(filtered)

        subscriber = rospy.Subscriber('/korey_3dgs/liosam_tf_raw', TFMessage, relay, queue_size=100)
    rospy.loginfo('已发布 %d 条静态 TF；位姿直接使用后端 TF，无 Odometry 转换', len(messages))
    rospy.spin()


if __name__ == '__main__':
    main()
