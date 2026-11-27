#!/bin/bash
set -eo pipefail
DEVICE_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
source /opt/ros/noetic/setup.bash
source "$DEVICE_ROOT/../catkin_ws/devel/setup.bash" --extend
exec roslaunch livox_ros_driver2 mid360s.launch "$@"
