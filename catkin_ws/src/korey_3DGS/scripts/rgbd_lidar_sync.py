#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Project: korey_3DGS | Author: korey | Created: 2026-11-30 | Version: 1.0.0
# Description: RGB-D 近似同步及精确来源记录；可选 LiDAR 在真实 RGB 时刻做运动补偿。
import copy
import csv
import threading
import time
import message_filters
import numpy as np
import rospy
import tf2_ros
from sensor_msgs.msg import Image, CameraInfo, PointCloud2
from rtabmap_msgs.msg import RGBDImage
from tf.transformations import quaternion_matrix
from korey_3dgs.alignment import transform_cloud
from korey_3dgs.runtime import get_runtime_configuration


def main():
    rospy.init_node('korey_rgbd_lidar_sync')
    c = get_runtime_configuration()
    buffer = tf2_ros.Buffer(cache_time=rospy.Duration(120))
    listener = tf2_ros.TransformListener(buffer)
    rgbd_publisher = rospy.Publisher(c['rtabmap']['topics']['rgbd_image'], RGBDImage, queue_size=5)
    cloud_publisher = rospy.Publisher(c['rtabmap']['topics']['scan_cloud'], PointCloud2, queue_size=5)
    # Sidecar 保留曝光/深度/原扫描时间，Node.stamp 始终为 RGB stamp。
    stream = open(c['database_path'] + '.rgbd_times.csv', 'a', buffering=1)
    writer = csv.writer(stream)
    lock = threading.Lock()
    rospy.on_shutdown(stream.close)

    def callback(rgb, depth, info, scan=None):
        try:
            cloud=None
            if scan is not None:
                # T_lidar(t_rgb)_scan(t_scan)，绝不使用 Time(0)，等待以墙钟为界。
                deadline=time.monotonic()+c['rtabmap']['ros']['wait_for_transform_duration']
                while True:
                    try:
                        transform = buffer.lookup_transform_full(c['sensors']['frames']['lidar'],rgb.header.stamp,scan.header.frame_id,scan.header.stamp,c['odom_frame'],rospy.Duration(0))
                        break
                    except tf2_ros.TransformException:
                        if time.monotonic()>=deadline or rospy.is_shutdown():
                            raise
                        time.sleep(.005)
                q, t = transform.transform.rotation, transform.transform.translation
                mat = quaternion_matrix([q.x,q.y,q.z,q.w])
                mat[:3,3] = [t.x,t.y,t.z]
                cloud = transform_cloud(scan, mat, rgb.header.stamp, c['sensors']['frames']['lidar'])
            message = RGBDImage()
            message.header = copy.copy(rgb.header)
            message.rgb, message.depth = rgb, depth
            message.rgb_camera_info, message.depth_camera_info = copy.deepcopy(info), copy.deepcopy(info)
            message.rgb_camera_info.header.stamp = rgb.header.stamp
            message.depth_camera_info.header.stamp = rgb.header.stamp
            with lock:
                writer.writerow([rgb.header.stamp.to_nsec(),depth.header.stamp.to_nsec(),info.header.stamp.to_nsec(),scan.header.stamp.to_nsec() if scan is not None else 0])
            rgbd_publisher.publish(message)
            if cloud is not None:
                cloud_publisher.publish(cloud)
        except (tf2_ros.TransformException, ValueError) as error:
            rospy.logwarn_throttle(2, 'RGB 时刻 LiDAR 对齐失败，跳过该帧: %s', error)

    subscribers = [message_filters.Subscriber(c['topics']['rgb'],Image,queue_size=c['rtabmap']['ros']['topic_queue_size'],buff_size=2**24),
                   message_filters.Subscriber(c['topics']['depth'],Image,queue_size=c['rtabmap']['ros']['topic_queue_size'],buff_size=2**24),
                   message_filters.Subscriber(c['topics']['camera_info'],CameraInfo,queue_size=c['rtabmap']['ros']['topic_queue_size'])]
    if c['system']['reconstruction']['use_lidar_cloud']:
        subscribers.append(message_filters.Subscriber(c['interface']['scan_topic'],PointCloud2,queue_size=c['rtabmap']['ros']['topic_queue_size'],buff_size=2**24))
    if c['input_sync']['approx']:
        synchronizer = message_filters.ApproximateTimeSynchronizer(subscribers,c['rtabmap']['ros']['sync_queue_size'],c['input_sync']['max_interval'])
    else:
        synchronizer = message_filters.TimeSynchronizer(subscribers,c['rtabmap']['ros']['sync_queue_size'])
    synchronizer.registerCallback(callback)
    rospy.spin()


if __name__=='__main__':
    main()
