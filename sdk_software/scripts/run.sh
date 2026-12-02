#!/usr/bin/env bash
set -eo pipefail
SDK_LAUNCH_ARGUMENTS=("$@")
set --
SDK_APP_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
if [[ ! -r /opt/ros/noetic/setup.bash || ! -r "$SDK_APP_ROOT/ros_ws/install/setup.bash" ]]; then
  echo '缺少 ROS Noetic 或应用 install space，请查看 docs/DEPENDENCIES.md 或运行 scripts/build.sh。' >&2
  exit 1
fi
source /opt/ros/noetic/setup.bash
source "$SDK_APP_ROOT/ros_ws/install/setup.bash"
export PYTHONPATH="$SDK_APP_ROOT${PYTHONPATH:+:$PYTHONPATH}"
export LD_LIBRARY_PATH="$SDK_APP_ROOT/ros_ws/install/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export OPENNI2_REDIST="$SDK_APP_ROOT/ros_ws/install/lib"
exec /usr/bin/python3 -m gui.main "${SDK_LAUNCH_ARGUMENTS[@]}"
