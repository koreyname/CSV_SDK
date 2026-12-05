# 系统与 SDK 依赖

目标：Ubuntu 20.04 amd64、Python 3.8、ROS1 Noetic、图形桌面与可用的 OpenGL（RViz）。本 DEB 不含完整离线 Ubuntu/ROS 依赖集合，不是未配置 ROS 源的新系统离线一键安装包。

## 全新系统准备

先启用可用的 Ubuntu focal main/universe 软件源。需要互联网和管理员权限；以下操作只在安装阶段执行，GUI 不调用 sudo。

```bash
sudo apt update
sudo apt install ca-certificates curl gnupg software-properties-common
sudo add-apt-repository universe
# 在本工程目录执行；安装 ROS 官方公钥（固定指纹核验）和 focal ROS1 源。
sudo bash scripts/initialize_ros_source.sh
sudo apt update
sudo apt install ./dist/korey-ros-sdk_1.1.0_amd64.deb
```

已有 ROS 源时不必重复添加本项目提供的源文件，应继续使用管理员现有的受签名验证配置。初始化脚本只新增自己的密钥和源，不替换全局 trusted.gpg，也不使用 trusted=yes 或关闭签名检查。如果官方密钥变更导致指纹不匹配，脚本停止，按官方文档更新验证记录后再配置。

ROS Noetic 已于 2025-05-31 结束官方支持。参考官方最终同步公告：https://discourse.openrobotics.org/t/new-packages-for-noetic-2025-05-29-final/44003 。密钥/软件源官方项目：https://github.com/ros-infrastructure/ros-apt-source 。最终快照入口：https://snapshots.ros.org/noetic/final/ 。若普通源未来不再提供 Noetic，须由管理员按快照自身的公钥及签名说明配置 final 快照并验证索引；不得简单禁用签名检查。

依赖探测应区分本机缓存与当前网络。dist/dependencies.json 记录实际构建机版本与 ELF 推导依赖；测试报告另列远程索引请求和独立 APT 缓存刷新结果。某镜像在本机可访问不保证新电脑所在网络也可访问。

## 运行与编译

运行依赖由 packaging/DEBIAN/control 和构建时 dpkg-shlibdeps 合并：ROS core、roslaunch/rospy/roscpp、RViz、sensor/std messages、cv_bridge、nodelet、rgbd_launch、image_proc/depth_image_proc、动态配置/相机内参管理、PyQt5、NumPy、OpenCV、YAML、libuvc、USB、udev 及实际 ELF 系统库。

需要从源码重新编译时，可按原 ROS_SDK/scripts/install_dependencies.sh 的依赖列表准备开发工具，再安装 python3-pyqt5 python3-opencv python3-yaml python3-numpy libgtest-dev ros-noetic-rostest。本项目 scripts/build.sh 仅编译，既不安装系统包，也不改变原工程。

Livox SDK2 共享库、Astra 驱动和厂商 OpenNI x64 库都随 DEB 安装在 /opt/korey-ros-sdk/ros_ws/install/lib。CustomMsg Python/C++ 生成运行文件来自真实 catkin install space。入口加载 /opt/ros/noetic 和应用 install space，设置 ROS_PACKAGE_PATH/PYTHONPATH/LD_LIBRARY_PATH 与 OPENNI2_REDIST。

1.1.0增加HP60C：构建时读取相邻`hp60c_ws/src/ascamera`，运行文件、加密配置和厂商库随catkin install安装；HP60C厂商库独立放在`ros_ws/install/lib/ascamera`并仅由相机进程加载。1.1.0的DEB包含这些新增文件。HP60C的USB VID:PID为`3482:6723`，无本地活动会话的用户可由管理员加入`plugdev`组；本机已有HP60C权限规则时不必重复安装。

USB：活动本地图形会话通过 uaccess 获得访问权限；无图形会话的用户可由管理员加入 video 组，注销重新登录。安装后重新插拔相机以应用规则。雷达主机网卡静态地址默认 192.168.1.5/24，实际设备 192.168.1.124；按设备真实配置自行在系统设置中调整，并在软件设置填写对应 IP。设置 JSON 地址不会改主机网卡或设备固件。
