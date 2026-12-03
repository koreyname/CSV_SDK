#!/usr/bin/env bash
set -eo pipefail

HP60C_WORKSPACE_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
HP60C_JOBS="${HP60C_BUILD_JOBS:-2}"
if [[ ! "$HP60C_JOBS" =~ ^[1-9][0-9]*$ ]]; then
    echo "HP60C_BUILD_JOBS must be a positive integer." >&2
    exit 2
fi
if [[ ! -f /opt/ros/noetic/setup.bash ]]; then
    echo "ROS Noetic was not found at /opt/ros/noetic." >&2
    exit 1
fi

source /opt/ros/noetic/setup.bash
mkdir -p "$HP60C_WORKSPACE_DIR/logs"
catkin_make -C "$HP60C_WORKSPACE_DIR" -j"$HP60C_JOBS" -l"$HP60C_JOBS" \
    -DPYTHON_EXECUTABLE=/usr/bin/python3 -DCMAKE_BUILD_TYPE=Release "$@" \
    2>&1 | tee "$HP60C_WORKSPACE_DIR/logs/build.log"
