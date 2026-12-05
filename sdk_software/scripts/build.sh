#!/usr/bin/env bash
set -eo pipefail
SDK_APP_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
SDK_SOURCE_ROOT="$(dirname -- "$SDK_APP_ROOT")"
JOBS="${KOREY_BUILD_JOBS:-2}"
[[ "$JOBS" =~ ^[1-9][0-9]*$ ]] || exit 2
mkdir -p "$SDK_APP_ROOT/build"
/usr/bin/python3 "$SDK_APP_ROOT/scripts/stage_drivers.py"
cmake -S "$SDK_SOURCE_ROOT/MID360S/Livox_SDK2" -B "$SDK_APP_ROOT/build/sdk2" \
  -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$SDK_APP_ROOT/build/sdk2-install" \
  "-DCMAKE_CXX_FLAGS=-ffile-prefix-map=$SDK_SOURCE_ROOT=/usr/src/korey-ros-sdk"
cmake --build "$SDK_APP_ROOT/build/sdk2" --parallel "$JOBS" --target livox_lidar_sdk_shared livox_lidar_sdk_static
cmake --install "$SDK_APP_ROOT/build/sdk2"
# Same isolation/install-space approach as packcing's archived build_deb.sh.
# A clean environment prevents unrelated development overlays entering setup files.
env -i HOME="$HOME" PATH=/usr/bin:/bin LANG=C.UTF-8 bash -c '
  set -e
  source /opt/ros/noetic/setup.bash
  catkin_make -C "$1/ros_ws" -j"$2" -l"$2" install \
    -DROS_EDITION=ROS1 -DPYTHON_EXECUTABLE=/usr/bin/python3 \
    -DCMAKE_BUILD_TYPE=Release -DCATKIN_ENABLE_TESTING=ON \
    -DCATKIN_WHITELIST_PACKAGES= \
    -DCMAKE_INSTALL_PREFIX="$1/ros_ws/install" \
    "-DCMAKE_CXX_FLAGS=-ffile-prefix-map=$(dirname -- "$1")=/usr/src/korey-ros-sdk" \
    "-DCMAKE_C_FLAGS=-ffile-prefix-map=$(dirname -- "$1")=/usr/src/korey-ros-sdk" \
    -DCMAKE_INSTALL_RPATH_USE_LINK_PATH=FALSE \
    -DLIVOX_LIDAR_SDK_INCLUDE_DIR="$1/build/sdk2-install/include" \
    -DLIVOX_LIDAR_SDK_LIBRARY="$1/build/sdk2-install/lib/liblivox_lidar_sdk_shared.so"
' bash "$SDK_APP_ROOT" "$JOBS"
install -m 644 "$SDK_APP_ROOT/build/sdk2-install/lib/liblivox_lidar_sdk_shared.so" "$SDK_APP_ROOT/ros_ws/install/lib/"
echo '构建完成：sdk_software/ros_ws/install'
