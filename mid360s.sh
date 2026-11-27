#!/bin/bash
set -e
ROS_SDK_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
exec /usr/bin/python3 "$ROS_SDK_ROOT/MID360S/tools/session.py" "$@"
