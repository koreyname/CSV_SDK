#!/usr/bin/env bash
set -eo pipefail
ROS_SDK_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
if [ ! -f "$ROS_SDK_ROOT/catkin_ws/devel/setup.bash" ]; then
  printf '请先运行 %s/scripts/setup.sh，详见 README.md。\n' "$ROS_SDK_ROOT" >&2
  exit 1
fi
source /opt/ros/noetic/setup.bash
source "$ROS_SDK_ROOT/catkin_ws/devel/setup.bash"
exec roslaunch sensor_bringup camera_lidar_imu.launch "$@"
