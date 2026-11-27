# Orbbec Astra ROS1 SDK 配置、编译与使用教程

本文说明如何在 Ubuntu 20.04 / ROS Noetic 上配置和编译当前 SDK，并启动 Astra Pro Plus 相机、检查输出话题。命令对应当前仓库源码和本机真机测试结果。

## 1. 适用环境

| 项目 | 已验证配置 |
| --- | --- |
| 操作系统 | Ubuntu 20.04.6 LTS，x86_64 |
| ROS | ROS1 Noetic |
| Python | Python 3.8，编译时使用 `/usr/bin/python3` |
| SDK / ROS 包名 | SDK 1.0.5，ROS 包名为 `astra_camera` |
| 相机 | Orbbec Astra Pro Plus |
| USB ID | 深度接口 `2bc5:060f`；彩色 UVC 接口 `2bc5:050f` |
| 关键依赖 | OpenCV 4.2、libuvc 0.0.6、SDK 随附的 x64 OpenNI2 库 |

以下步骤假设已经安装 ROS Noetic，且 ROS 和 Ubuntu 的软件源可用。其他相机型号需要选择 `launch/` 下对应的启动文件；本文的 IR 模式和实测数据仅针对 Astra Pro Plus。仓库虽然包含 ARM / ARM64 库，本次未验证这些平台。

## 2. 设置源码和工作空间路径

在同一个 Bash 终端中按顺序执行配置、依赖安装和编译步骤。当前机器的目录如下；迁移到其他主机时，修改第一行的源码路径即可。

```bash
cd "$HOME/my_work/ROS_SDK/ros_astra_camera"
export ASTRA_SDK_DIR="$(pwd -P)"
export ASTRA_WS="$(dirname "$ASTRA_SDK_DIR")/catkin_ws"
source /opt/ros/noetic/setup.bash
```

对应的目录结构为：

```text
ROS_SDK/
├── ros_astra_camera/               # SDK 源码，ROS 包名为 astra_camera
└── catkin_ws/                      # catkin 工作空间
    ├── src/astra_camera -> ../../ros_astra_camera
    ├── build/                     # 本机编译缓存
    ├── devel/                     # 本机编译产物和环境脚本
    └── validation/                # 本教程的启动配置；当前机器另有测试日志
```

## 3. 安装编译和运行依赖

```bash
sudo apt-get update
sudo apt-get install -y \
  build-essential cmake pkg-config \
  libopencv-dev libboost-system-dev libboost-thread-dev \
  libuvc-dev libusb-1.0-0-dev libudev-dev \
  python3-catkin-pkg python3-empy \
  ros-noetic-catkin ros-noetic-roscpp ros-noetic-sensor-msgs \
  ros-noetic-camera-info-manager ros-noetic-dynamic-reconfigure \
  ros-noetic-image-transport ros-noetic-nodelet \
  ros-noetic-message-generation ros-noetic-message-runtime \
  ros-noetic-cv-bridge ros-noetic-rgbd-launch ros-noetic-tf2-ros
```

本仓库当前的 CMake 配置使用 `libuvc_LIBRARIES` 链接 libuvc，已使用 Ubuntu 的 `libuvc-dev` 编译通过。按本文环境配置时，无需另外源码安装 libuvc。OpenNI2 使用仓库内的 `include/openni2_redist/x64/`，迁移源码时必须保留此目录及其 `OpenNI2/Drivers/`。

## 4. 配置 USB 访问权限

先连接相机，检查 USB 设备：

```bash
lsusb -d 2bc5:
```

当前 Astra Pro Plus 的两个相关 ID 为 `2bc5:060f` 和 `2bc5:050f`；`lsusb` 显示的设备名称可能是通用字符串，应结合 ID 和 SDK 枚举结果判断型号。

安装仓库提供的 udev 规则：

```bash
sudo install -m 644 "$ASTRA_SDK_DIR/56-orbbec-usb.rules" \
  /etc/udev/rules.d/56-orbbec-usb.rules
sudo udevadm control --reload-rules
sudo udevadm trigger --action=change --subsystem-match=usb --attr-match=idVendor=2bc5
```

如果权限仍未生效，重新插拔相机。完成后应能以普通用户启动驱动，无需使用 `sudo roslaunch`。设备编号可能在重新插拔后变化，不要固定使用某个 `/dev/bus/usb/001/038` 路径。

## 5. 创建工作空间并编译

首次创建源码链接时执行以下命令。若 `src/astra_camera` 已经正确指向当前源码目录，跳过 `ln -s`；不要把同名的实体源码目录当作链接覆盖。

```bash
mkdir -p "$ASTRA_WS/src"
ln -s "$ASTRA_SDK_DIR" "$ASTRA_WS/src/astra_camera"
```

编译并加载工作空间环境：

```bash
source /opt/ros/noetic/setup.bash
cd "$ASTRA_WS"
catkin_make -j4 -DPYTHON_EXECUTABLE=/usr/bin/python3
source "$ASTRA_WS/devel/setup.bash"
rospack find astra_camera
```

`rospack find` 应输出当前工作空间中 SDK 的路径。机器同时运行其他计算任务时，可以将 `-j4` 改为 `-j2`。

启动驱动前，可单独检查设备枚举：

```bash
rosrun astra_camera astra_list_devices
```

本次测试枚举到 1 台设备，并读取到序列号 `ACRF3530031`。设备枚举程序和后面的 SDK 测试程序应在相机驱动停止时运行，以免争用 USB 接口。

可选的 SDK 自带采集测试：

```bash
rosrun astra_camera astra_test_wrapper
```

该程序会打开设备、列出支持的模式并短暂采集深度数据。Astra Pro Plus 的 RGB 使用独立 UVC 接口，所以此程序报告 `No Color sensor available`、彩色回调数为 0，不代表完整 ROS 驱动无法输出 RGB。

## 6. 创建并使用 Astra Pro Plus 启动配置

原始启动文件为：

```bash
roslaunch astra_camera astraproplus.launch
```

该文件继承的默认 `ir_mode=68` 表示 `640×480@15 Hz`，本次相机不支持这一 IR 模式，会出现 `Unsupported IR video mode`。推荐使用下面的配置，将 `ir_mode` 设为 `69`，即 `640×480@30 Hz`。

首次配置或迁移新主机后，生成启动文件：

```bash
mkdir -p "$ASTRA_WS/validation"
cat > "$ASTRA_WS/validation/astraproplus_noetic.launch" <<'LAUNCH'
<launch>
  <param name="/camera/driver/ir_mode" type="int" value="69" />
  <include file="$(find astra_camera)/launch/astraproplus.launch" />
</launch>
LAUNCH
```

在当前终端启动：

```bash
source "$ASTRA_WS/devel/setup.bash"
roslaunch "$ASTRA_WS/validation/astraproplus_noetic.launch"
```

`roslaunch` 在没有 ROS Master 时会自动启动 Master，无需另开终端执行 `roscore`。在启动终端按 `Ctrl+C` 停止驱动并释放相机。

### 以后每次打开新终端的完整启动命令

当前机器可以直接执行：

```bash
source /opt/ros/noetic/setup.bash
source "$HOME/my_work/ROS_SDK/catkin_ws/devel/setup.bash"
roslaunch "$HOME/my_work/ROS_SDK/catkin_ws/validation/astraproplus_noetic.launch"
```

新终端不会自动保留前面定义的 `ASTRA_WS`，因此这里使用完整路径；其他机器按实际工作空间位置修改。

本配置的主要行为：

| 配置 | 含义 |
| --- | --- |
| 相机命名空间 `/camera` | 下文话题和服务均以此为前缀 |
| UVC RGB：640×480、30 Hz、MJPEG | USB 传输使用 MJPEG，ROS 彩色图像实测输出 `rgb8` |
| `ir_mode=69`、`depth_mode=69` | IR 和深度的请求模式为 640×480@30 Hz |
| `depth_registration=true` | 启用硬件深度到彩色配准 |
| `color_depth_synchronization=false` | 未启用该 SDK 的彩深同步开关；本次未验证跨流硬同步 |

图像采集和点云处理按订阅需求启动。只启动驱动、不订阅图像或点云时，不一定持续出流；`rostopic hz`、图像查看器或 SLAM 节点的订阅会触发相应输出。

## 7. 主要话题及数据含义

下表针对上述 Astra Pro Plus 启动配置。ROS 消息中的 `encoding` 和 `header` 是判断数据格式与坐标系的依据，不能只看话题名称中的 `raw` 或 `registered`。

| 话题 | 消息类型 / 编码 | 内容和单位 |
| --- | --- | --- |
| `/camera/rgb/image_raw` | `sensor_msgs/Image`，实测 `rgb8` | 彩色图像，每像素 3 个 8 位通道 |
| `/camera/rgb/camera_info` | `sensor_msgs/CameraInfo` | 彩色相机的内参、畸变参数、投影矩阵及图像尺寸 |
| `/camera/rgb/image_rect_color` | `sensor_msgs/Image` | `image_proc` 根据相机参数生成的校正后彩色图像 |
| `/camera/depth/image_raw` | `sensor_msgs/Image`，实测 `16UC1` | 16 位整数深度，单位毫米；0 表示无效深度 |
| `/camera/depth/camera_info` | `sensor_msgs/CameraInfo` | 驱动深度输出对应的相机参数 |
| `/camera/depth_registered/image_raw` | `sensor_msgs/Image`，实测 `32FC1` | 本版本经重映射输出的浮点深度，单位米；无效深度为 NaN |
| `/camera/depth_registered/camera_info` | `sensor_msgs/CameraInfo` | 配准深度对应的相机信息，存在下文说明的坐标系问题 |
| `/camera/ir/image` | `sensor_msgs/Image`，实测 `mono16` | 16 位红外强度图，数值是亮度，不是距离 |
| `/camera/ir/camera_info` | `sensor_msgs/CameraInfo` | 驱动 IR 输出的相机信息；几何参数仍需结合配准配置核对 |
| `/camera/depth/points` | `sensor_msgs/PointCloud2` | XYZ 点云，坐标单位米，无 RGB 颜色字段 |
| `/camera/depth_registered/points` | `sensor_msgs/PointCloud2` | XYZRGB 有色点云，含 `x`、`y`、`z`、`rgb` 字段；坐标单位米 |
| `/tf_static` | `tf2_msgs/TFMessage` | 相机机身、深度和彩色光学坐标系之间的静态变换 |

### 深度格式和配准的区别

- `16UC1` 的深度值 1000 表示约 1 米；`32FC1` 的深度值 1.0 表示约 1 米。读取浮点深度时应过滤 NaN。当前 SDK 的浮点转换将整数值 0 和 `0x7FF`（2047）视为无效并转成 NaN，直接读取整数深度时也应了解这一处理约定。
- 当前 SDK 在驱动层启用硬件配准，因此 `/camera/depth/image_raw` 这一路也受 `depth_registration` 开关影响，不能因为话题名是 `depth` 就认定它一定是未配准深度。
- 配准表示深度像素向彩色图像坐标对齐；图像校正表示依据内参和畸变参数处理图像。两者的含义不同。
- 点云坐标系以消息的 `header.frame_id` 为准。光学坐标系按右、下、前分别对应 X、Y、Z；在 RViz 中可使用 `camera_link` 作为 Fixed Frame。

### CameraInfo 的字段

`K` 是 3×3 内参矩阵，其中 `K[0]=fx`、`K[4]=fy`、`K[2]=cx`、`K[5]=cy`；`D` 是畸变系数，`R` 是校正矩阵，`P` 是投影矩阵。处理图像时还应核对 `width`、`height`、时间戳及 `header.frame_id`。

本次测试中，配准深度图的 `frame_id` 为 `camera_rgb_optical_frame`，而 `/camera/depth_registered/camera_info` 的 `frame_id` 仍为 `camera_depth_optical_frame`；相机信息中的主点还包含源码默认的深度 / IR 像素偏移。这是当前 SDK 的已知输出问题，本教程的启动配置仅修正 IR 模式，没有修复此问题。接入 RGB-D SLAM 前，需要核对配准图像所用的内参、图像坐标系和时间同步，不能仅修改一个 `frame_id` 字符串就认定几何关系已经正确。

## 8. 查看话题、帧率和设备信息

保持驱动运行，在另一个已加载工作空间环境的终端中执行：

```bash
source "$HOME/my_work/ROS_SDK/catkin_ws/devel/setup.bash"
rosnode list
rostopic list

rostopic hz /camera/rgb/image_raw
rostopic hz /camera/depth/image_raw
rostopic hz /camera/depth_registered/image_raw
rostopic hz /camera/depth_registered/points
rostopic hz /camera/ir/image
```

每条 `rostopic hz` 会持续运行，按 `Ctrl+C` 结束后再运行下一条；同时测量多个话题可使用多个终端。点云处理会额外占用 CPU。

查看图像编码和坐标系，无需打印整幅图像数据：

```bash
rostopic echo -n 1 /camera/depth/image_raw/encoding
rostopic echo -n 1 /camera/depth_registered/image_raw/encoding
rostopic echo -n 1 /camera/depth_registered/image_raw/header
rostopic echo -n 1 /camera/depth_registered/camera_info
```

查询设备型号、序列号和版本：

```bash
rosservice call /camera/get_device_type
rosservice call /camera/get_serial
rosservice call /camera/get_version
```

可选安装可视化工具：

```bash
sudo apt-get install -y ros-noetic-rqt-image-view ros-noetic-rviz
rqt_image_view
```

在 `rqt_image_view` 中选择图像话题。IR 为 16 位强度图，显示过暗时需要合适的显示范围或归一化；显示效果不改变原消息的数值含义。运行 `rviz` 后，将 Fixed Frame 设为 `camera_link`，添加 PointCloud2，并选择 `/camera/depth_registered/points` 查看有色点云。

## 9. 本机真机测试记录

2026-11-20，在 Ubuntu 20.04.6 / ROS Noetic / x86_64、Astra Pro Plus（序列号 `ACRF3530031`）上完成编译和采集测试：

| 输出 | 分辨率 | 实测接收帧率 |
| --- | --- | --- |
| RGB | 640×480 | 约 30.04 Hz |
| 配准浮点深度 | 640×480 | 约 25.13 Hz |
| XYZRGB 有色点云 | 640×480 | 约 11.47 Hz |
| IR | 640×480 | 约 30.00 Hz |
| 16 位整数深度 | 640×480 | 约 30.00 Hz |

RGB、配准浮点深度和有色点云在一次 20 秒联合订阅中测量；IR 和整数深度在另一次约 6 秒的联合订阅中测量。测试时机器还运行其他计算任务，上述数值是该次接收结果，并非帧率保证。设备型号 / 序列号 / 版本服务和两路光学坐标系到 `camera_link` 的 TF 查询也已验证。

当前机器的 `catkin_ws/validation/` 中保留了：

- `build.log`：完整编译日志。
- `devices.log`、`wrapper_test.log`：SDK 设备枚举和自带采集测试结果。
- `driver.log`：使用修正 IR 模式的配置启动驱动的日志。
- `streams.json`、`ir_raw_depth.json`：实测帧率、消息编码、有效深度比例等结果。
- `astraproplus_noetic.launch`：本教程生成的启动配置。

这些是本机测试记录，不是 SDK 源码的一部分；迁移时可以按第 6 节重新生成启动配置。

## 10. 迁移到另一台 Ubuntu 20.04 主机

1. 复制当前版本的整个 `ros_astra_camera/` 源码目录，保留已有 CMake 修改及随附的 OpenNI2 库。
2. 在新主机安装 ROS Noetic，按第 2～4 节设置实际路径、安装依赖和 udev 规则。
3. 创建新工作空间和指向新源码位置的链接，按第 5 节重新编译。
4. 按第 6 节生成启动配置，再按第 8 节检查设备和话题。

不要直接复用旧主机的 `build/`、`devel/`、`cmake-build-debug/` 或指向旧路径的 `src/astra_camera` 软链接。这些目录或链接包含旧机器的路径信息。x86_64 以外的平台需要单独验证相应 OpenNI2 库和运行环境。

## 11. 常见问题

| 现象 | 检查和处理 |
| --- | --- |
| `Could not find camera_info_manager`、找不到 `libuvc` | 完成第 3 节依赖安装，并先加载 `/opt/ros/noetic/setup.bash` 再编译 |
| `Resource not found: astra_camera` | 加载对应工作空间的 `devel/setup.bash`，检查 `src/astra_camera` 的链接位置 |
| `Permission denied`、无法打开 USB 设备 | 检查第 4 节 udev 规则是否安装；重新插拔相机；避免同时运行多个相机程序 |
| `Unsupported IR video mode ... 640x480@15Hz` | 使用第 6 节的启动配置，设置 `ir_mode=69` |
| 已有节点和话题，但看不到连续图像 | 订阅图像话题以触发采集；检查驱动日志中是否有打开设备失败的报错 |
| 缺少 `camera.yaml` 或 `depth_*.yaml` 标定文件 | 本次测试中仍通过设备参数得到非零内参并正常出流；这不代表已经完成独立标定或配准精度验证 |
| `Unable to set auto_focus`、`iris`、`pantilt` 等警告 | 部分 UVC 控制不受此相机支持；本次测试中这些警告未阻止 RGB 出流 |
| 点云帧率低于图像帧率 | 检查 CPU 负载和处理链；对比图像话题实测帧率，不需要点云时可取消点云订阅 |

## 许可证

Copyright 2019 Orbbec Ltd. 本 SDK 使用 Apache License 2.0，详见 [LICENSE](LICENSE)。
