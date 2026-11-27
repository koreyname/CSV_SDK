#!/bin/bash
set -eo pipefail
DEVICE_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
mkdir -p "$DEVICE_ROOT/logs"
if [ ! -x "$DEVICE_ROOT/Viewer/LivoxViewer2/Binaries/Linux/LivoxViewer2" ] || \
   [ ! -f "$DEVICE_ROOT/tools/libviewer_ifaddrs_compat.so" ] || \
   [ ! -f "$DEVICE_ROOT/sdk_install/lib/liblivox_lidar_sdk_shared.so" ]; then
    printf '请先运行 ROS_SDK/scripts/setup.sh --with-viewer 恢复并构建 Viewer 环境。\n' >&2
    exit 1
fi
if ! /usr/bin/python3 "$DEVICE_ROOT/tools/prepare_viewer_network.py" \
     > "$DEVICE_ROOT/logs/viewer-network-prepare.log" 2>&1; then
    printf '雷达未就绪，Viewer 将继续以离线方式打开。\n'
fi
export LD_PRELOAD="$DEVICE_ROOT/tools/libviewer_ifaddrs_compat.so${LD_PRELOAD:+:$LD_PRELOAD}"
cd "$DEVICE_ROOT/Viewer"
exec ./LivoxViewer2/Binaries/Linux/LivoxViewer2 LivoxViewer2 -windowed -ResX=1280 -ResY=720 "$@"
