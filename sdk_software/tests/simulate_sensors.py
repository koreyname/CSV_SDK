#!/usr/bin/python3
"""Synthetic ROS sensor data, for isolated Masters only. Never opens hardware.

All frame IDs are SIMULATION_* and the log explicitly identifies synthetic data.
--drop-after pauses publishing; --zero-depth and --pc2 exercise failure/format cases.
"""
import argparse
import math
import time

import numpy as np
import rospy
from sensor_msgs.msg import CameraInfo, Image, Imu, PointCloud2
from sensor_msgs import point_cloud2
from std_msgs.msg import Header
from std_msgs.msg import String
from livox_ros_driver2.msg import CustomMsg, CustomPoint


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--drop-after', type=float, default=0)
    parser.add_argument('--zero-depth', action='store_true')
    parser.add_argument('--pc2', action='store_true')
    parser.add_argument('--depth32', action='store_true')
    parser.add_argument('--wrong-type', action='store_true')
    parser.add_argument('--rgb-topic', default='/camera/rgb/image_rect_color')
    parser.add_argument('--depth-topic', default='/camera/depth_registered/image_raw')
    parser.add_argument('--rgb-info-topic', default='/camera/rgb/camera_info')
    parser.add_argument('--depth-info-topic', default='/camera/depth/camera_info')
    args = parser.parse_args(rospy.myargv()[1:])
    rospy.init_node('sdk_SIMULATION', anonymous=True)
    rospy.logwarn('SIMULATION ONLY: synthetic RGB/Depth/CustomMsg/IMU; no real hardware validation')
    publishers = {
        'rgb': rospy.Publisher(args.rgb_topic, Image, queue_size=1),
        'depth': rospy.Publisher(args.depth_topic, Image, queue_size=1),
        'rgb_info': rospy.Publisher(args.rgb_info_topic, CameraInfo, queue_size=1),
        'depth_info': rospy.Publisher(args.depth_info_topic, CameraInfo, queue_size=1),
        'lidar': rospy.Publisher('/livox/lidar', String if args.wrong_type else PointCloud2 if args.pc2 else CustomMsg, queue_size=1),
        'imu': rospy.Publisher('/livox/imu', Imu, queue_size=1),
    }
    yy, xx = np.indices((240, 320))
    rgb = np.stack(((xx % 256), (yy % 256), ((xx + yy) % 256)), axis=-1).astype(np.uint8)
    depth = (500 + 4000 * xx / 320).astype(np.uint16)
    depth[:, :12] = 0
    if args.zero_depth:
        depth[:] = 0
    if args.depth32:
        depth = depth.astype(np.float32) * .001
        depth[:, :12] = np.nan
    start = time.monotonic()
    last_camera = last_lidar = 0.0
    rate = rospy.Rate(200)
    while not rospy.is_shutdown():
        now = time.monotonic()
        if args.drop_after and now - start > args.drop_after:
            time.sleep(.02)
            continue
        stamp = rospy.Time.now()
        imu = Imu(header=Header(stamp=stamp, frame_id='SIMULATION_imu'))
        imu.linear_acceleration.z = 9.81
        publishers['imu'].publish(imu)
        if now - last_camera >= 1 / 30:
            last_camera = now
            for key, array, encoding in [('rgb', rgb, 'rgb8'), ('depth', depth, '32FC1' if args.depth32 else '16UC1')]:
                message = Image(header=Header(stamp=stamp, frame_id='SIMULATION_camera'),
                    height=240, width=320, encoding=encoding, is_bigendian=0,
                    step=int(array.strides[0]), data=array.tobytes())
                publishers[key].publish(message)
                info = CameraInfo(header=message.header, height=240, width=320,
                                  K=[250, 0, 160, 0, 250, 120, 0, 0, 1])
                publishers[key + '_info'].publish(info)
        if now - last_lidar >= .1:
            last_lidar = now
            header = Header(stamp=stamp, frame_id='SIMULATION_livox_frame')
            points = [CustomPoint(offset_time=i * 1000, x=3 * math.cos(i / 30),
                y=3 * math.sin(i / 30), z=.4 * math.sin(i / 15), reflectivity=i % 256,
                tag=0, line=i % 4) for i in range(600)]
            if args.pc2:
                from sensor_msgs.msg import PointField
                fields = [PointField(name=n, offset=4*i, datatype=PointField.FLOAT32, count=1) for i,n in enumerate(('x', 'y', 'z', 'intensity'))]
                cloud = point_cloud2.create_cloud(header, fields, [(p.x, p.y, p.z, p.reflectivity) for p in points])
            else:
                cloud = CustomMsg(header=header, timebase=stamp.to_nsec(), point_num=len(points), points=points)
            publishers['lidar'].publish(String(data='SIMULATION wrong message type') if args.wrong_type else cloud)
        rate.sleep()


if __name__ == '__main__':
    main()
