#!/usr/bin/env bash
set -eo pipefail
SDK_APP_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
source /etc/os-release
printf '系统：%s，架构：%s\n' "$PRETTY_NAME" "$(dpkg --print-architecture)"
[[ "$ID" == ubuntu && "$VERSION_ID" == 20.04 && "$(dpkg --print-architecture)" == amd64 ]] || exit 1
source /opt/ros/noetic/setup.bash
source "$SDK_APP_ROOT/ros_ws/install/setup.bash"
export LD_LIBRARY_PATH="$SDK_APP_ROOT/ros_ws/install/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
/usr/bin/python3 - <<'PY'
import PyQt5.QtCore, yaml, numpy, cv2, rospy, cv_bridge
from livox_ros_driver2.msg import CustomMsg
print('Python/Qt/ROS/图像处理与 CustomMsg 运行文件：通过')
print('Qt', PyQt5.QtCore.QT_VERSION_STR, 'OpenCV', cv2.__version__)
PY
for package in astra_camera ascamera livox_ros_driver2 sdk_cloud_converter rgbd_launch rviz; do
  rospack find "$package"
done
MISSING=0
while IFS= read -r -d '' SDK_ELF; do
  if [[ "$(head -c 4 "$SDK_ELF")" == $'\x7fELF' ]]; then
    SDK_LDD="$(ldd "$SDK_ELF" 2>&1 || true)"
    if [[ "$SDK_LDD" == *'not found'* ]]; then
      printf '缺少动态库：%s\n%s\n' "$SDK_ELF" "$SDK_LDD"
      MISSING=1
    fi
  fi
done < <(find "$SDK_APP_ROOT/ros_ws/install/lib" -type f -print0)
ip -br -4 addr
lsusb -d 2bc5: || true
lsusb -d 3482:6723 || true
echo '本检查不连接或停止设备，不改网络；设备状态请以 GUI 持续收到有效消息为准。'
exit "$MISSING"
