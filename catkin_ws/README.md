# 相机 + MID360S 激光雷达 + IMU 联合启动

本工作区使用 **ROS1 Noetic**，通过一个 launch 同时启动 **Orbbec Astra Pro Plus 相机**、**Livox MID360S 激光雷达**和**雷达内置 IMU**。launch 内已添加中文注释。

**从 Git 克隆到另一台主机时，先按 [仓库根目录迁移指南](../README.md) 执行 `scripts/setup.sh`。** 本文保留原机操作和历史测试记录；其中 `/home/korey/...` 请替换为实际检出路径，测试日志只保留在原机，Git 仓库不包含这些生成文件。

IMU 由 `livox_ros_driver2` 自动启用，点云和 IMU 共用一个雷达驱动节点；这里使用的是 MID360S 内置 IMU。如果使用外接串口 IMU，需要另外接入对应型号的驱动。

## 1. 当前机器快速启动

当前机器已安装 ROS Noetic，并已有相机、雷达驱动和 Livox SDK2。首次使用新增启动包时，先编译一次：

```bash
cd /home/korey/my_work/ROS_SDK/catkin_ws
# 使用现有脚本编译整个工作区，并指定本地 Livox SDK2 路径。
../MID360S/tools/build.sh

source /opt/ros/noetic/setup.bash
source /home/korey/my_work/ROS_SDK/catkin_ws/devel/setup.bash
roslaunch sensor_bringup camera_lidar_imu.launch
```

以后每次打开新 Bash 终端，执行：

```bash
source /opt/ros/noetic/setup.bash
source /home/korey/my_work/ROS_SDK/catkin_ws/devel/setup.bash
roslaunch sensor_bringup camera_lidar_imu.launch
```

启动前在原终端按 `Ctrl+C` 停止已经运行的 Livox 驱动、Livox Viewer 或相机程序，避免重复访问设备、重复节点名及 UDP 端口冲突。`roslaunch` 会在需要时自动启动 ROS Master，无需单独运行 `roscore`；在启动终端按 `Ctrl+C` 停止此次启动。

如果已有雷达驱动运行，想保留它并补启动相机，可使用：

```bash
roslaunch sensor_bringup camera_lidar_imu.launch enable_lidar:=false
```

## 2. 目录与环境

```text
ROS_SDK/
├── ros_astra_camera/                 # 相机源码，包名 astra_camera
├── livox_ros_driver2/                # Livox ROS 驱动及网络配置
├── MID360S/
│   ├── Livox_SDK2/                   # Livox SDK2 源码
│   ├── sdk_install/                  # 本地 SDK2 头文件和库
│   └── tools/build.sh                # 当前机器的工作区编译入口
└── catkin_ws/
    ├── README.md
    ├── src/
    │   ├── astra_camera -> ../../ros_astra_camera
    │   ├── livox_ros_driver2 -> ../../livox_ros_driver2
    │   └── sensor_bringup/
    │       └── launch/camera_lidar_imu.launch
    ├── build/
    └── devel/setup.bash
```

本文针对 Ubuntu 20.04、x86_64、ROS1 Noetic 和 Python 3。相机通过 USB 连接，雷达通过以太网连接并独立供电。其他相机或雷达型号需要调整对应驱动和配置文件。

## 3. 首次配置或迁移新主机

### 3.1 设置路径、安装依赖

以下命令假设 ROS Noetic 已安装、Ubuntu 和 ROS 软件源可用。在同一个 Bash 终端依次执行；迁移时修改 `ROS_SDK_ROOT`：

```bash
export ROS_SDK_ROOT=/home/korey/my_work/ROS_SDK
export SENSOR_WS="$ROS_SDK_ROOT/catkin_ws"
source /opt/ros/noetic/setup.bash

sudo apt-get update
sudo apt-get install -y \
  build-essential cmake pkg-config \
  libopencv-dev libboost-system-dev libboost-thread-dev libboost-chrono-dev \
  libuvc-dev libusb-1.0-0-dev libudev-dev libapr1-dev libpcl-dev \
  python3-catkin-pkg python3-empy python3-rospkg \
  ros-noetic-catkin ros-noetic-roslaunch ros-noetic-roscpp ros-noetic-rospy \
  ros-noetic-sensor-msgs ros-noetic-std-msgs \
  ros-noetic-camera-info-manager ros-noetic-dynamic-reconfigure \
  ros-noetic-image-transport ros-noetic-image-proc ros-noetic-depth-image-proc \
  ros-noetic-nodelet ros-noetic-message-generation ros-noetic-message-runtime \
  ros-noetic-cv-bridge ros-noetic-rgbd-launch ros-noetic-tf2-ros \
  ros-noetic-rosbag ros-noetic-pcl-ros
```

相机使用源码随附的 OpenNI2 库；复制源码时保留 `ros_astra_camera/include/openni2_redist/`。相机单独配置的细节见 [相机 README](../ros_astra_camera/README.md)。

### 3.2 配置相机 USB 权限

```bash
# Astra Pro Plus 的相关 USB ID 为 2bc5:050f 和 2bc5:060f。
lsusb -d 2bc5:

sudo install -m 644 "$ROS_SDK_ROOT/ros_astra_camera/56-orbbec-usb.rules" \
  /etc/udev/rules.d/56-orbbec-usb.rules
sudo udevadm control --reload-rules
sudo udevadm trigger --action=change --subsystem-match=usb --attr-match=idVendor=2bc5
```

如果权限仍未生效，重新插拔相机，然后以普通用户启动。运行驱动时不需要 `sudo roslaunch`。

### 3.3 准备 Livox SDK2

本机已有 `MID360S/sdk_install/include/livox_lidar_api.h` 和 `MID360S/sdk_install/lib/liblivox_lidar_sdk_static.a`，可跳过此步。新主机建议从随附源码重新编译：

```bash
cmake -S "$ROS_SDK_ROOT/MID360S/Livox_SDK2" \
  -B "$ROS_SDK_ROOT/MID360S/sdk_build" \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_INSTALL_PREFIX="$ROS_SDK_ROOT/MID360S/sdk_install"
cmake --build "$ROS_SDK_ROOT/MID360S/sdk_build" -j4
cmake --install "$ROS_SDK_ROOT/MID360S/sdk_build"
```

SDK 安装到当前用户目录，无需 `sudo make install`。从其他机器迁移时，不要复用含旧路径的 CMake 编译缓存。

### 3.4 配置雷达网络

默认配置文件为 [MID360s_config.json](../livox_ros_driver2/config/MID360s_config.json)，注意型号中的 `s`，不要与 `MID360_config.json` 混用。

| 配置项 | 当前值 | 含义 |
| --- | --- | --- |
| `Mid360s.host_net_info[0].host_ip` | `192.168.1.5` | 接雷达网卡在电脑上的 IPv4 地址 |
| `lidar_configs[0].ip` | `192.168.1.124` | 雷达自身的 IPv4 地址 |
| 主机点云 UDP 端口 | `56301` | `host_net_info` 中的 `point_data_port` |
| 主机 IMU UDP 端口 | `56401` | `host_net_info` 中的 `imu_data_port` |
| 其他主机 UDP 端口 | `56101`、`56201`、`56501` | 控制、推送消息和日志 |

先给雷达供电并连接网线，查看电脑网卡：

```bash
ip -br -4 addr
```

在 Ubuntu 网络设置中，将接雷达的有线网卡 IPv4 改为手动，地址设为 `192.168.1.5`、掩码 `255.255.255.0`；直连雷达时一般无需为这条连接填写网关和 DNS。不要把 Wi-Fi 或其他正在使用的网卡误改为这个地址。

如仅需临时添加地址，确认网卡名称后执行下面的示例；本机已配置该地址时跳过，重启后该命令添加的地址不会保留：

```bash
# 本机连接雷达的网卡为 enx00e04c360cc1；其他主机必须换成实际名称。
sudo ip addr add 192.168.1.5/24 dev enx00e04c360cc1
sudo ip link set enx00e04c360cc1 up
```

如果使用其他 IP，同时修改网卡地址和 JSON 中的 `host_ip`，并确保电脑与雷达在同一子网且地址不冲突。修改 JSON 的 `lidar_configs[0].ip` 只改变驱动要连接的设备地址，不能替代修改雷达本身的 IP。启用防火墙时，需要允许来自雷达 IP 的上述主机 UDP 端口。

可辅助检查路由和连接：

```bash
ip route get 192.168.1.124
ping -c 3 192.168.1.124
```

最终以启动后点云和 IMU 是否持续收到消息为准。

### 3.5 检查源码链接、编译工作区

当前工作区已有两个源码链接。新主机仅在对应路径不存在时创建，已有同名目录或链接应先确认内容，不要直接覆盖：

```bash
mkdir -p "$SENSOR_WS/src"
# 首次创建时执行；已存在且正确则跳过。
ln -s "$ROS_SDK_ROOT/ros_astra_camera" "$SENSOR_WS/src/astra_camera"
ln -s "$ROS_SDK_ROOT/livox_ros_driver2" "$SENSOR_WS/src/livox_ros_driver2"
```

确保新增的 `src/sensor_bringup/` 也已复制到工作区，然后编译：

```bash
source /opt/ros/noetic/setup.bash
cd "$SENSOR_WS"
catkin_make -j4 -l4 \
  -DROS_EDITION=ROS1 \
  -DPYTHON_EXECUTABLE=/usr/bin/python3 \
  -DLIVOX_LIDAR_SDK_INCLUDE_DIR="$ROS_SDK_ROOT/MID360S/sdk_install/include" \
  -DLIVOX_LIDAR_SDK_LIBRARY="$ROS_SDK_ROOT/MID360S/sdk_install/lib/liblivox_lidar_sdk_static.a"
source "$SENSOR_WS/devel/setup.bash"

rospack find astra_camera
rospack find livox_ros_driver2
rospack find sensor_bringup
```

内存紧张时将 `-j4 -l4` 改为 `-j2 -l2`。迁移新主机时重新生成 `build/`、`devel/`，不要沿用旧机器的生成目录和绝对路径软链接。

可选：将以下两行手动加入 `~/.bashrc`，新终端会自动加载环境；如已有同样内容，不要重复添加：

```bash
source /opt/ros/noetic/setup.bash
source /home/korey/my_work/ROS_SDK/catkin_ws/devel/setup.bash
```

## 4. 启动参数与示例

统一启动文件：[camera_lidar_imu.launch](src/sensor_bringup/launch/camera_lidar_imu.launch)。下列命令均需先加载 ROS 和工作区环境。

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `enable_camera` | `true` | 启动相机 |
| `enable_lidar` | `true` | 启动雷达点云及其内置 IMU |
| `camera_name` | `camera` | 相机命名空间，同时影响相机话题和 TF 名称 |
| `camera_device_id` | `#1` | OpenNI 深度设备选择；RGB UVC 选择仍由上游 launch 的 `index` 控制 |
| `camera_ir_mode` | `69` | 当前相机支持的 IR 模式：640×480、30 Hz |
| `depth_registration` | `true` | 相机硬件深度配准 |
| `lidar_config` | 驱动包内 `config/MID360s_config.json` | 雷达网络与设备配置文件的完整路径 |
| `xfer_format` | `1` | `0` 为标准 `PointCloud2`；`1` 为 Livox `CustomMsg`，同时为 RViz 转换发布 `/livox/lidar_points` |
| `publish_freq` | `10.0` | 雷达点云发布频率，单位 Hz；不改变 IMU 频率 |
| `publish_lidar_tf` | `true` | 发布 `camera_link → livox_frame` 的静态安装关系；随 `enable_lidar` 关闭 |
| `lidar_x`、`lidar_y`、`lidar_z` | `0.0`、`0.0`、`0.08` | 雷达原点相对相机机身坐标系的位置，单位米；Z 向上为正 |
| `lidar_roll`、`lidar_pitch`、`lidar_yaw` | 均为 `0.0` | 雷达相对相机的 RPY，单位弧度 |
| `publish_imu_tf` | `true` | 发布 `livox_frame → imu_link` 静态 TF；随 `enable_lidar` 关闭 |
| `imu_frame_id` | `imu_link` | `/livox/imu` 的 `frame_id` 和 IMU 静态 TF 的子坐标系 |
| `imu_x`、`imu_y`、`imu_z` | `0.011`、`0.02329`、`-0.04412` | IMU 原点在雷达点云坐标系中的位置，单位米；方向与雷达同向 |

```bash
# 相机 + 雷达点云 + IMU，默认输出 CustomMsg，并额外为 RViz 发布 PointCloud2。
roslaunch sensor_bringup camera_lidar_imu.launch

# 接入需要 Livox CustomMsg 的下游算法时，切换点云格式。
roslaunch sensor_bringup camera_lidar_imu.launch xfer_format:=1 publish_freq:=20.0

# 直接输出标准 PointCloud2，不启动转换节点。
roslaunch sensor_bringup camera_lidar_imu.launch xfer_format:=0

# 使用自定义 JSON；将路径替换为实际存在的文件。
roslaunch sensor_bringup camera_lidar_imu.launch lidar_config:=/absolute/path/MID360s_config.json

# 仅启动相机。
roslaunch sensor_bringup camera_lidar_imu.launch enable_lidar:=false

# 仅启动雷达点云 + 内置 IMU。
roslaunch sensor_bringup camera_lidar_imu.launch enable_camera:=false

# 雷达在相机正上方 8 cm，RPY 为 0；这也是默认安装关系。
roslaunch sensor_bringup camera_lidar_imu.launch lidar_z:=0.08

# 已由机器人 URDF 或其他节点发布相同 TF 时，关闭这里的发布器。
roslaunch sensor_bringup camera_lidar_imu.launch publish_lidar_tf:=false

# 已由其他节点发布 IMU 外参 TF 时，关闭本包的 IMU TF 发布器。
roslaunch sensor_bringup camera_lidar_imu.launch publish_imu_tf:=false
```

这些命令是不同使用方式，不要同时启动多份驱动。没有单独的 `enable_imu` 参数：Livox 驱动自动启用设备 IMU，`enable_imu_bag` 只是内部录包选项，不控制 IMU 消息发布。

## 5. 主要话题与验证

默认 `camera_name:=camera`、`xfer_format:=1` 时：

| 话题 | 消息类型 | 内容 |
| --- | --- | --- |
| `/camera/rgb/image_raw` | `sensor_msgs/Image` | RGB 图像 |
| `/camera/rgb/camera_info` | `sensor_msgs/CameraInfo` | 彩色相机参数 |
| `/camera/depth/image_raw` | `sensor_msgs/Image` | 16 位整数深度，当前相机配置下单位毫米 |
| `/camera/depth_registered/image_raw` | `sensor_msgs/Image` | 浮点深度，当前驱动下单位米 |
| `/camera/depth_registered/points` | `sensor_msgs/PointCloud2` | 相机生成的有色点云 |
| `/livox/lidar` | `livox_ros_driver2/CustomMsg` | 原始雷达点云，供算法使用；`xfer_format:=0` 时为 `sensor_msgs/PointCloud2` |
| `/livox/lidar_points` | `sensor_msgs/PointCloud2` | 仅 `xfer_format:=1` 时由转换节点提供，供 RViz 显示 |
| `/livox/imu` | `sensor_msgs/Imu` | 雷达内置 IMU 的角速度和加速度原始数据，默认 `frame_id=imu_link` |

保持 launch 运行，在另一个已加载环境的终端执行：

```bash
source /opt/ros/noetic/setup.bash
source /home/korey/my_work/ROS_SDK/catkin_ws/devel/setup.bash
rosnode list
rostopic list

# 同时订阅四路传感器，检查是否持续出流；Ctrl+C 结束统计。
rostopic hz /camera/rgb/image_raw /camera/depth/image_raw /livox/lidar /livox/imu
```

相机按订阅需求出流，仅看见话题名不代表已收到图像；`rostopic hz` 会实际订阅。检查类型、时间戳和坐标系：

```bash
rostopic type /livox/lidar
rostopic echo -n 1 /camera/rgb/image_raw/header
rostopic echo -n 1 /livox/lidar/header
rostopic echo -n 1 /livox/imu
rostopic echo -n 1 /livox/imu/header/frame_id
```

IMU 消息中的 `orientation` 不是已解算的姿态，使用前还需核对驱动的单位、协方差约定和下游算法要求。当前驱动直接转发 SDK 加速度值，不能仅凭 `sensor_msgs/Imu` 类型认定已经完成单位转换。

可选录制常用数据（需预留磁盘空间，`Ctrl+C` 结束）：

```bash
rosbag record -O sensors.bag \
  /camera/rgb/image_raw /camera/rgb/camera_info \
  /camera/depth/image_raw /camera/depth/camera_info \
  /livox/lidar /livox/imu /tf /tf_static
```

可选安装并运行图像、点云查看工具：

```bash
sudo apt-get install -y ros-noetic-rqt-image-view ros-noetic-rviz
rqt_image_view
# 另一个终端运行：
rviz
```

在图像工具中选择 `/camera/rgb/image_raw`。RViz 同时查看相机和雷达时，将 **Global Options → Fixed Frame** 设为 `camera_link`，添加 **TF** 显示坐标轴，再添加两项 **PointCloud2**：雷达在 `xfer_format:=1` 时选择 `/livox/lidar_points`，在 `xfer_format:=0` 时选择 `/livox/lidar`；相机选择 `/camera/depth_registered/points`。也可以把 Fixed Frame 设为 `livox_frame`，同一 TF 树中的相机点云会通过静态变换显示。

转换节点保留 header、XYZ，将 reflectivity 转成 FLOAT32 intensity，不改变原始 `/livox/lidar`。原始逐点 offset_time、tag、line 仍在 CustomMsg 中；转换话题用于显示，不作为需要这些字段的算法输入。输出无人订阅时跳过转换；格式 `0` 或 `enable_lidar:=false` 时不启动转换节点。`mid360s.launch` 及其随 launch 打开的 RViz 同样按格式自动选择话题。

## 6. 坐标系与同步

雷达点云使用 `livox_frame`，内置 IMU 使用 `imu_link`；相机使用上游驱动发布的 `camera_link` 和光学坐标系。统一 launch 默认发布两条静态外参，形成 `camera_link → livox_frame → imu_link`：

```text
父坐标系：camera_link
子坐标系：livox_frame
平移 XYZ：(0, 0, +0.08) m
旋转 RPY：(0, 0, 0) rad
含义：雷达原点位于相机机身坐标系的正上方 8 cm，暂按坐标轴同向处理。
```

这里的平移定义在 `camera_link` 中，不是 `camera_rgb_optical_frame`；相机光学坐标系的 Z 轴向前，不能将“正上方 8 cm”直接写成光学坐标系的 Z 平移。相机到雷达的外参是用户指定的临时安装值，并非标定结果；后续可通过 `lidar_x/y/z` 和 `lidar_roll/pitch/yaw` 替换为实际外参。

第二条是雷达与内置 IMU 之间的固定安装关系，来自 MID360S 用户手册第 21 页“IMU 数据”，也与 [官网用户手册](https://terra-1-g.djicdn.com/65c028cd298f4669a7f0e40e50ba1131/Mid-360S/UM/20260601/Livox_Mid-360s_User_Manual_zh-cn.pdf)第 21 页一致：

```text
父坐标系：livox_frame（雷达点云原点）
子坐标系：imu_link（IMU 感应芯片原点）
平移 XYZ：(+0.011, +0.02329, -0.04412) m
旋转 RPY：(0, 0, 0) rad
含义：IMU 原点在雷达坐标系中的位置；两个坐标系的轴方向相同。
```

统一 launch 将 `imu_frame_id` 设置为 `imu_link`，重新编译后的 Livox ROS1 驱动使用它填写 IMU 消息头，点云仍为 `livox_frame`。IMU 的时间戳、角速度和加速度数值保持原样；TF 描述芯片的位置，不把芯片处的加速度移算到雷达原点。参数服务器未设置 `imu_frame_id` 时，驱动保留旧默认值 `livox_frame`。如果在同一个仍运行的 ROS Master 上切回原有独立 Livox launch，先用 `rosparam delete /imu_frame_id` 清除统一 launch 留下的参数，或显式设回 `livox_frame`；参数是在驱动启动时读取的。

如果下游算法要求的 `lidar2IMU` 定义为 `p_imu = R * p_lidar + t`，在上述同向坐标轴下应使用 `R=I`、`t=(-0.011, -0.02329, +0.04412)` m。这是上述 TF 的逆变换，不能仅凭参数名称判断平移符号。算法是否从 TF 读取外参由其实现决定，不能假定发布 TF 就会自动填写算法配置。不要把这组 IMU 芯片偏移填入雷达 JSON 的 `extrinsic_parameter` 字段。

更改 `camera_name` 时，相机到雷达 TF 的父坐标系会跟随变为 `<camera_name>_link`。仅启动雷达时也会保留两条静态安装关系；`enable_lidar:=false` 时都不发布。`publish_lidar_tf` 和 `publish_imu_tf` 可分别关闭对应的 TF，以避免与机器人 URDF 或其他节点重复发布。关闭 IMU TF 不会修改 IMU 消息的 `frame_id`，届时应由外部节点提供到 `imu_link` 的变换。`imu_frame_id` 不能设置为父坐标系 `livox_frame` 后仍开启 IMU TF，否则会形成无效的自连接。

修改 launch 文件不会自动更新已运行的进程。请在原启动终端按 `Ctrl+C`，然后重新执行：

```bash
roslaunch sensor_bringup camera_lidar_imu.launch
```

在已加载环境的另一个终端核对变换（`Ctrl+C` 结束）：

```bash
rosrun tf tf_echo camera_link livox_frame
# 另一个终端检查雷达到 IMU；平移应为 0.011、0.02329、-0.04412 米。
rosrun tf tf_echo livox_frame imu_link
```

第一条命令应看到相机到雷达的 Translation 为 `[0.000, 0.000, 0.080]`，第二条命令对应雷达到 IMU 的平移 `[0.011, 0.02329, -0.04412]`；两者 RPY 均为 0。如果需要以 `map` 或 `globalmap` 为 Fixed Frame，还需由定位或建图系统发布该坐标系到当前传感器 TF 树的连接。

更新驱动源码后，先按第 1 节重新编译，再重启原 launch；仅编辑 launch 而仍使用旧驱动二进制时，IMU 消息头仍会是旧的 `livox_frame`。

一个 launch 同时启动多个驱动，只表示它们在同一 ROS 系统运行，并不保证相机、雷达、IMU 的时间同步。接入 SLAM 前应核对时间戳、时间基准和同步方案。当前相机驱动的配准深度图与对应 CameraInfo 还存在已记录的坐标系、内参问题，详见 [相机 README 的数据说明](../ros_astra_camera/README.md#7-主要话题及数据含义)。

## 7. 常见问题

| 现象 | 检查方法 |
| --- | --- |
| `Resource not found: sensor_bringup` | 确认 `src/sensor_bringup` 已存在，重新编译并 `source devel/setup.bash` |
| `Livox SDK2 not found` 或链接库不存在 | 完成 SDK2 编译，检查 `LIVOX_LIDAR_SDK_INCLUDE_DIR` 和 `LIVOX_LIDAR_SDK_LIBRARY` |
| 相机打不开或权限不足 | 检查 USB、udev 规则、供电，并关闭其他占用相机的程序 |
| `Unsupported IR video mode` | 当前 Astra Pro Plus 使用 `camera_ir_mode:=69`，其他型号需要核对支持模式 |
| 有相机话题但没有图像 | 用 `rostopic hz` 订阅触发出流，并检查相机节点日志 |
| 雷达端口绑定失败、节点反复退出 | 检查是否已有 Livox ROS 驱动或 Viewer 占用设备和 UDP 端口 |
| 没有 `/livox/lidar` 或 `/livox/imu` 数据 | 核对供电、主机网卡 IP、JSON、路由、防火墙以及设备发现日志；只列出节点不等于已收到数据 |
| IMU 无数据但点云正常 | 检查日志中 `successfully enable Livox Lidar imu` 及 IMU 主机 UDP 端口 `56401` 是否放通 |
| IMU 消息仍标记为 `livox_frame` | 重新编译并重启统一 launch，确认 `/imu_frame_id` 为 `imu_link`，且使用当前工作区的驱动二进制 |
| RViz 无法同时显示相机和雷达 | 重启修改后的 launch，设置 Fixed Frame 为 `camera_link`，确认 `publish_lidar_tf:=true` 并添加 TF；使用 `map/globalmap` 时还需对应的定位 TF |
| 图像或点云频率偏低 | 检查 USB 带宽、CPU 负载和网络丢包，减少不需要的点云处理订阅 |

## 8. 本次验证

2026-11-27，在当前 Ubuntu 20.04.6 / ROS Noetic / x86_64 主机完成：

- 工作区编译通过，`rospack find sensor_bringup` 可定位新增包。
- ROS launch 解析检查通过：默认全部启动、仅相机、仅雷达、全部关闭，以及相机命名空间、深度配准、点云格式、发布频率、配置路径的参数覆盖。
- 使用 `roslaunch sensor_bringup camera_lidar_imu.launch` 实际启动全部设备，同时订阅四路消息 15 秒，结果如下。

| 数据 | 收到消息数 | 实测接收频率 | 格式 / 坐标系 |
| --- | --- | --- | --- |
| RGB 图像 | 420 | 29.97 Hz | 640×480、`rgb8` |
| 深度图像 | 446 | 29.96 Hz | 640×480、`16UC1` |
| 雷达点云 | 150 | 10.00 Hz | `PointCloud2`、`livox_frame` |
| 内置 IMU | 2999 | 199.67 Hz | `sensor_msgs/Imu`、`livox_frame`（首次测试的旧标签，后续已配置为 `imu_link`） |

图像统计包含订阅后的设备启动等待时间；频率按第一条至最后一条收到的消息计算，因此消息数不一定等于频率乘以 15 秒。以上为本次短时接收结果，不是持续运行帧率保证。自定义点云格式等参数已验证解析，未逐项进行硬件运行测试；新主机从零安装流程未在干净系统重放。

相机日志仍有未找到独立标定文件、部分 UVC 控制不支持的警告，本次未阻止 RGB 和深度出流；测量结果不代表已完成相机内外参标定或传感器同步验证。

验证文件：

- 编译日志：`validation/sensor_bringup_build.log`（原机日志）
- 完整联合启动日志：`validation/sensor_bringup_all.log`（原机日志）
- [四路数据接收记录](validation/sensor_bringup_streams.json)

测试结束后已停止本次启动的节点并释放设备，可按第 1 节自行启动。

### 静态外参更新验证

随后按用户指定的安装关系增加 `camera_link → livox_frame` 静态 TF：雷达在相机正上方 0.08 m，RPY 暂为 0。本次更新已完成工作区编译，以及默认、仅相机、仅雷达、关闭 TF、全部关闭、自定义 XYZ/RPY 和相机名称的六种解析检查。

在隔离的 ROS Master 上运行从实际 launch 解析得到的静态 TF 节点，查得正向平移 `[0, 0, 0.08]`、单位旋转四元数 `[0, 0, 0, 1]`，反向平移 Z 为 `-0.08`，验证通过。验证后已停止隔离测试节点；未重启当前正在使用的硬件驱动。当前运行的旧 launch 需要按第 6 节重启，才会加载新增 TF。

- 本次编译日志：`validation/sensor_bringup_tf_build.log`（原机日志）
- [正反向 TF 验证记录](validation/sensor_bringup_tf.json)

### 雷达到内置 IMU 外参更新验证

继续按手册配置 `livox_frame → imu_link` 平移 `(0.011, 0.02329, -0.04412)` m、RPY 为 0，并为 ROS1 驱动增加 `imu_frame_id` 参数。此版本已完成：

- 整个工作区编译通过；默认、仅相机、仅雷达、关闭 IMU TF、关闭相机到雷达 TF、全部关闭和自定义 IMU 参数共七种配置解析通过。
- 在隔离 ROS Master 上验证实际发布的雷达到 IMU 正向、逆向 TF，以及相机到 IMU 的组合变换。组合后的 IMU 原点在相机坐标系为 `(0.011, 0.02329, 0.03588)` m。
- 无硬件集成检查直接复用编译后的驱动对象，将合成 IMU 样本送入真实数据队列，订阅真实驱动发布的消息：未配置参数时为 `livox_frame`，配置后分别为 `imu_link` 和自定义帧名；时间戳、三轴角速度和三轴加速度均保持不变。修改前，同一检查已能复现“期望 `imu_link` 却收到 `livox_frame`”。

无硬件检查期间未停止或重启用户的硬件驱动。随后原 launch 收到中断并正常退出，确认设备端口空闲后，使用更新后的统一 launch 完成一次 15 秒联合硬件订阅验证：RGB 约 30.03 Hz、深度 30.00 Hz、雷达点云 10.00 Hz、IMU 200.01 Hz；实际 IMU 消息标签为 `imu_link`，点云为 `livox_frame`，相机到 IMU 的 TF 链可查询。

验证结束后已停止本次启动的全部设备节点和测试 Master，设备已释放。可按第 1 节启动，并通过 `rostopic echo -n 1 /livox/imu/header/frame_id` 确认消息标签为 `imu_link`。

- 本次编译日志：`validation/sensor_bringup_imu_build.log`（原机日志）
- [IMU 外参及组合 TF 验证记录](validation/sensor_bringup_imu_tf.json)
- IMU 消息检查结果：`validation/imu_frame_after.log`（原机日志）
- [更新后联合硬件验证记录](validation/sensor_bringup_imu_live.json)
- 更新后联合硬件启动日志：`validation/sensor_bringup_imu_live.log`（原机日志）

重新编译后，可在工作区运行以下无硬件检查，不会连接雷达：

```bash
source /opt/ros/noetic/setup.bash
source /home/korey/my_work/ROS_SDK/catkin_ws/devel/setup.bash
cd /home/korey/my_work/ROS_SDK/catkin_ws
/usr/bin/python3 validation/check_imu_frame.py
```
