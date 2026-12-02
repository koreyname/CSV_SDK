#!/usr/bin/env bash
set -eo pipefail
SDK_APP_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
source /opt/ros/noetic/setup.bash
source "$SDK_APP_ROOT/ros_ws/install/setup.bash"
export PYTHONPATH="$SDK_APP_ROOT${PYTHONPATH:+:$PYTHONPATH}"
export LD_LIBRARY_PATH="$SDK_APP_ROOT/ros_ws/install/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
cd "$SDK_APP_ROOT"
/usr/bin/python3 -m unittest discover -s tests -p test_core.py -v
catkin_make -C "$SDK_APP_ROOT/ros_ws" -j2 -l2 run_tests_sdk_cloud_converter
catkin_test_results "$SDK_APP_ROOT/ros_ws/build/test_results/sdk_cloud_converter"
/usr/bin/python3 tests/integration_gui.py "$@"
