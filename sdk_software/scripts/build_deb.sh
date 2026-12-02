#!/usr/bin/env bash
set -eo pipefail
SDK_APP_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
if [[ "${1:-}" != --skip-build ]]; then
  "$SDK_APP_ROOT/scripts/build.sh"
fi
[[ -r "$SDK_APP_ROOT/ros_ws/install/setup.bash" ]] || { echo '请先编译'; exit 1; }
/usr/bin/python3 "$SDK_APP_ROOT/packaging/build_package.py"
