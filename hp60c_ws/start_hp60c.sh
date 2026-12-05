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

# Keep repeated starts from replacing the node and reopening the same USB device.
mkdir -p "$HP60C_WORKSPACE_DIR/logs"
exec 9>"$HP60C_WORKSPACE_DIR/logs/hp60c.launch.lock"
if ! flock -n 9; then
    echo "HP60C launch is already running. Use the existing camera process." >&2
    exit 1
fi
if timeout 4s /usr/bin/python3 - <<'PY' >/dev/null 2>&1
import sys
import rosnode

try:
    running = rosnode.rosnode_ping('/ascamera_hp60c', max_count=1)
except Exception:
    running = False
sys.exit(0 if running else 1)
PY
then
    echo "HP60C node /ascamera_hp60c is already running. Do not start a second launch." >&2
    echo "Check images: rostopic hz /ascamera_hp60c/rgb0/image" >&2
    exit 1
fi
exec roslaunch ascamera hp60c.launch "$@"
