#!/usr/bin/env bash
set -eo pipefail

HP60C_WORKSPACE_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
if [[ ! -f "$HP60C_WORKSPACE_DIR/devel/setup.bash" ]]; then
    echo "Build this workspace first: $HP60C_WORKSPACE_DIR/build.sh" >&2
    exit 1
fi
source /opt/ros/noetic/setup.bash
source "$HP60C_WORKSPACE_DIR/devel/setup.bash"

HP60C_COMPILER_TARGET="$(gcc -dumpmachine)"
HP60C_LIBRARY_DIR="$HP60C_WORKSPACE_DIR/src/ascamera/libs/lib/$HP60C_COMPILER_TARGET"
if [[ ! -r "$HP60C_LIBRARY_DIR/libAngstrongCameraSdk.so" ]]; then
    echo "SDK library not found for $HP60C_COMPILER_TARGET: $HP60C_LIBRARY_DIR" >&2
    exit 1
fi
export LD_LIBRARY_PATH="$HP60C_LIBRARY_DIR${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
exec roslaunch ascamera hp60c.launch "$@"
