#!/usr/bin/env bash
# 从当前检出目录重建本机环境，不依赖 korey 的用户名或原目录。
set -eo pipefail
ROS_SDK_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
jobs=4
prepare_only=false
install_deps=false
with_viewer=false

usage() {
  cat <<'HELP'
用法：./scripts/setup.sh [--install-deps] [--with-viewer] [--jobs N] [--prepare-only]
  --install-deps  安装 apt 依赖及相机 udev 规则（需要 sudo、已配置 ROS Noetic 软件源）
  --with-viewer   从仓库内校验过的压缩包恢复 Viewer，并应用已验证的兼容修正
  --jobs N        编译并发数，默认 4，内存较小时使用 2
  --prepare-only  仅准备相对源码链接，不安装依赖、不编译、不连接硬件
HELP
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --install-deps) install_deps=true; shift ;;
    --with-viewer) with_viewer=true; shift ;;
    --prepare-only) prepare_only=true; shift ;;
    --jobs)
      if [[ ! "${2:-}" =~ ^[1-9][0-9]*$ ]]; then
        printf '错误：--jobs 需要一个正整数。\n' >&2
        exit 2
      fi
      jobs="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) printf '未知参数：%s\n' "$1" >&2; usage >&2; exit 2 ;;
  esac
done

for package in ros_astra_camera livox_ros_driver2; do
  if [ ! -d "$ROS_SDK_ROOT/$package" ]; then
    printf '缺少源码目录：%s\n' "$ROS_SDK_ROOT/$package" >&2
    exit 1
  fi
done

# 只替换软链接；同名真实目录可能包含用户源码，必须保留。
for package in astra_camera livox_ros_driver2; do
  link="$ROS_SDK_ROOT/catkin_ws/src/$package"
  if [ -e "$link" ] && [ ! -L "$link" ]; then
    printf '拒绝覆盖已有源码目录或文件：%s\n' "$link" >&2
    exit 1
  fi
done
mkdir -p "$ROS_SDK_ROOT/catkin_ws/src" "$ROS_SDK_ROOT/MID360S/logs"
ln -sfn ../../ros_astra_camera "$ROS_SDK_ROOT/catkin_ws/src/astra_camera"
ln -sfn ../../livox_ros_driver2 "$ROS_SDK_ROOT/catkin_ws/src/livox_ros_driver2"
if "$prepare_only"; then
  printf '源码相对链接已准备：%s\n' "$ROS_SDK_ROOT"
  exit 0
fi

source /etc/os-release
if [ "$ID" != ubuntu ] || [ "$VERSION_ID" != 20.04 ] || [ "$(uname -m)" != x86_64 ]; then
  printf '此迁移入口已验证的平台为 Ubuntu 20.04 / x86_64 / ROS1 Noetic。\n' >&2
  exit 1
fi
if "$install_deps"; then
  "$ROS_SDK_ROOT/scripts/install_dependencies.sh"
fi
if [ ! -f /opt/ros/noetic/setup.bash ]; then
  printf '请先安装 ROS1 Noetic 并配置软件源，详见根目录 README.md。\n' >&2
  exit 1
fi
source /opt/ros/noetic/setup.bash

# SDK2 从随附源码构建，避免旧主机静态库及 CMake 缓存造成 ABI/路径问题。
cmake -S "$ROS_SDK_ROOT/MID360S/Livox_SDK2" \
  -B "$ROS_SDK_ROOT/MID360S/sdk_build" \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_INSTALL_PREFIX="$ROS_SDK_ROOT/MID360S/sdk_install"
cmake --build "$ROS_SDK_ROOT/MID360S/sdk_build" --parallel "$jobs" \
  --target livox_lidar_sdk_static livox_lidar_sdk_shared
cmake --install "$ROS_SDK_ROOT/MID360S/sdk_build"

cc -shared -fPIC -O2 -pthread \
  "$ROS_SDK_ROOT/MID360S/tools/viewer_ifaddrs_compat.c" \
  -o "$ROS_SDK_ROOT/MID360S/tools/libviewer_ifaddrs_compat.so" -ldl

catkin_make -C "$ROS_SDK_ROOT/catkin_ws" -j"$jobs" -l"$jobs" \
  -DROS_EDITION=ROS1 -DPYTHON_EXECUTABLE=/usr/bin/python3 \
  -DLIVOX_LIDAR_SDK_INCLUDE_DIR="$ROS_SDK_ROOT/MID360S/sdk_install/include" \
  -DLIVOX_LIDAR_SDK_LIBRARY="$ROS_SDK_ROOT/MID360S/sdk_install/lib/liblivox_lidar_sdk_static.a"

if "$with_viewer"; then
  "$ROS_SDK_ROOT/scripts/restore_viewer.sh"
fi
printf '\n构建完成。配置好雷达网卡后，运行：\n  %s/start_sensors.sh\n' "$ROS_SDK_ROOT"
