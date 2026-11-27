#!/usr/bin/env bash
# 前提：Ubuntu 20.04 的 Ubuntu/ROS Noetic apt 软件源可用。
set -eo pipefail
ROS_SDK_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
sudo apt-get update
sudo apt-get install -y \
  build-essential cmake pkg-config git unzip usbutils iproute2 \
  libopencv-dev libboost-system-dev libboost-thread-dev libboost-chrono-dev \
  libuvc-dev libusb-1.0-0-dev libudev-dev libapr1-dev libpcl-dev \
  libgtk-3-0 libnss3 libasound2 libxss1 libglu1-mesa \
  python3-catkin-pkg python3-empy python3-rospkg \
  ros-noetic-ros-base ros-noetic-catkin ros-noetic-roslaunch \
  ros-noetic-roscpp ros-noetic-rospy ros-noetic-sensor-msgs ros-noetic-std-msgs \
  ros-noetic-camera-info-manager ros-noetic-dynamic-reconfigure \
  ros-noetic-image-transport ros-noetic-image-proc ros-noetic-depth-image-proc \
  ros-noetic-nodelet ros-noetic-message-generation ros-noetic-message-runtime \
  ros-noetic-cv-bridge ros-noetic-rgbd-launch ros-noetic-tf ros-noetic-tf2-ros \
  ros-noetic-rosbag ros-noetic-pcl-ros ros-noetic-rviz ros-noetic-rqt-image-view
sudo install -m 644 "$ROS_SDK_ROOT/ros_astra_camera/56-orbbec-usb.rules" \
  /etc/udev/rules.d/56-orbbec-usb.rules
sudo udevadm control --reload-rules
sudo udevadm trigger --action=change --subsystem-match=usb --attr-match=idVendor=2bc5
printf '依赖与相机权限已配置；必要时重新插拔相机。\n'
