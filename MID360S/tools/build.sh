#!/bin/bash
set -eo pipefail
DEVICE_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
ROS_SDK_ROOT="$(dirname -- "$DEVICE_ROOT")"
source /opt/ros/noetic/setup.bash
catkin_make -C "$ROS_SDK_ROOT/catkin_ws" -DROS_EDITION=ROS1 \
  -DPYTHON_EXECUTABLE=/usr/bin/python3 \
  -DLIVOX_LIDAR_SDK_INCLUDE_DIR="$DEVICE_ROOT/sdk_install/include" \
  -DLIVOX_LIDAR_SDK_LIBRARY="$DEVICE_ROOT/sdk_install/lib/liblivox_lidar_sdk_static.a" \
  -j4 -l4 "$@"
