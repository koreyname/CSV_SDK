# Korey ROS SDK

作者：korey · 版本：1.1.0 · Ubuntu 20.04 amd64 / ROS1 Noetic / Python 3.8 / PyQt5。

中文桌面端相机、LiDAR 与内置 IMU 管理软件。包括相机型号选择（Astra Pro Plus / HP60C）、持续数据状态监控、RGB-D 双图显示、原始图像保存、独立 C++ CustomMsg → PointCloud2 转换及自动配置 RViz。仅管理驱动与可视化，不包含 SLAM、定位或重建。

## 安装与启动

```bash
# 在 sdk_software 目录中，已配置 Ubuntu 和 ROS Noetic APT 源时：
sudo apt install ./dist/korey-ros-sdk_1.1.0_amd64.deb
korey-ros-sdk
# 或在应用菜单选择 Korey ROS SDK 传感器管理
```

全新系统先按 [依赖说明](docs/DEPENDENCIES.md) 初始化软件源。本 DEB 包含Astra、HP60C、Livox驱动，Livox SDK2共享库、OpenNI及HP60C运行库、CustomMsg生成文件与转换节点；其余ROS/Qt/系统库通过APT安装，不提供完整离线依赖集合。厂商二进制的对外再分发条款缺失问题见[第三方说明](docs/THIRD_PARTY.md)。

从当前工程运行：

```bash
./scripts/build.sh
./scripts/run.sh
# 自定义 Master / YAML：
./scripts/run.sh --master-uri http://localhost:11311 --config /path/to/settings.yaml
```

运行软件无需 root。安装后重新插拔相机，雷达网卡需由用户在系统设置中配置为实际所需的地址，默认主机 192.168.1.5/24、雷达 192.168.1.124。GUI 中填写 IP 只改变自己的驱动 JSON 副本，不会修改网卡或雷达固件。

## 操作

1. 启动时检测 Master；无本地 Master 时自动启动，已有时复用。检测到外部驱动则自动接入，标记“外部管理”。
2. 点击“连接相机”“连接 LiDAR”或一键连接。持续收到至少三条有效消息、且两路数据都正常才显示绿色成功。无效深度、缺少 IMU、类型不符或部分数据流显示橙色；掉线/超时显示红色。蓝色连接中、灰色未连接。
3. 相机测试左右显示 RGB/深度。深度显示范围仅影响伪彩色；鼠标显示原始深度的米值。16UC1 按毫米转换，32FC1 按米读取，无效值显示黑色。保存 RGB PNG、原始深度 NPY；uint16 深度另存无损 PNG，并附 encoding/stamp 元数据。
4. LiDAR 测试自动检查实际类型。CustomMsg 时启动独立转换节点并等待有效 PointCloud2，再打开配置好的 RViz；PointCloud2 输入直接显示。Fixed Frame 来自实际消息，显示强度、Grid/Axes、实时点云，Decay Time=0。
5. 关闭相机测试或 RViz 只关闭预览相关资源，驱动继续工作。重复测试会复用同一窗口/节点。断开外部驱动只分离订阅，保留原进程；自有驱动由监督进程按 PID 身份释放。
6. 日志按 INFO/WARN/ERROR 着色，清空只清屏，完整日志仍保留在磁盘；可导出。关闭主窗会异步释放订阅、可视化与自有驱动，最后关闭自有 Master。

设置窗口提供常用参数和完整 YAML，校验后原子保存，下次启动生效。改变自有相机命名空间时需同步修改相应订阅话题；自有 LiDAR 使用 SDK 固定的 /livox/lidar 与 /livox/imu，话题映射可用于接入外部驱动。软件不改变相机内参/时间戳；默认沿用已有 SDK 的相机参数，独立标定文件可填写 URL。

目标频率与滑动窗口实际接收频率分开显示。消息时间戳和主机接收时间分开显示；两者之差没有被称为真实传感器延迟。超时判断采用单调时钟。PTP 仍是原 SDK 的独立管理员功能，不是连接成功的前提。

### HP60C 相机选择与连接（2026-12-05 源码集成）

```bash
cd /path/to/sdk_software
./scripts/run.sh
```

在相机卡片的“相机型号”中选择 **HP60C**，点击“连接相机”，收到持续有效RGB和深度后显示绿色“连接成功”。点击“测试相机连接”打开彩色/深度双图。需要切换到Astra时，先断开相机并等待驱动退出，再切换型号。软件保存每个型号的独立配置，下次启动恢复上次选择；原有不含型号字段的Astra用户配置继续按Astra加载。

HP60C使用原生`/ascamera_hp60c/rgb0/image`、`/ascamera_hp60c/depth0/image_raw`及对应的`camera_info`话题。保留`rgb0/depth0`结构，避免破坏厂商按话题名控制开流的逻辑。设置窗口可修改HP60C请求帧率；默认请求30fps，实机双640×480约15Hz，主界面分别显示请求值和实际接收频率。深度为`16UC1`，按毫米转换成米显示与测距，原始数值保存流程不变。

外部RViz查看HP60C点云时，添加`PointCloud2`，话题选择`/ascamera_hp60c/depth0/points`，`Fixed Frame`选择`ascamera_hp60c_color_0`，颜色可选`AxisColor`或`FlatColor`。当前HP60C与LiDAR的安装外参尚未标定，不能直接用`livox_frame`显示相机点云。相机测试按钮仍显示RGB/深度双图。

驱动已修复“先订阅RGB/深度，再打开RViz无点云”的开流状态错误：HP60C默认流记录为实际的depth/RGB/XYZ标志，避免把通用掩码中的无效高位传给SDK。修改驱动后需执行`./scripts/build.sh`更新软件使用的install目录；现有DEB需重新打包才会包含该修复。

构建脚本从相邻`hp60c_ws/src/ascamera`复制已修复TF的驱动到独立构建目录，安装驱动、加密配置和厂商库到本软件的`ros_ws/install`。运行时不再依赖原HP60C工作区的build/devel；厂商库位于`ros_ws/install/lib/ascamera`，只向HP60C子进程提供库路径。软件仅使用SDK原有配置和开流流程，不增加曝光、时间戳或配准修正。1.1.0的DEB已包含HP60C；更早的安装包不包含此次新增功能。

同一台相机只运行一套驱动。检测到所选型号的外部驱动时复用，标记“外部管理”；断开只分离本软件订阅。软件自有驱动在断开或退出时释放。HP60C的USB权限需覆盖`3482:6723`设备本身，仅有`/dev/video*`权限不够；打包规则已包含对应的`plugdev/uaccess`授权。

实机回归命令（先释放HP60C，测试使用独立Master，结束后清理自身进程）：

```bash
source /opt/ros/noetic/setup.bash
source ros_ws/install/setup.bash
PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}" /usr/bin/python3 tests/integration_hp60c.py --hardware
```

2026-12-05验证结果见`tests/artifacts/hp60c-final/hardware.json`及[测试报告](docs/TEST_REPORT.md#hp60c-集成验证2026-12-05)。

当前源码已修复带行补齐字节的深度图被误读、误报无效的问题，预览与原始深度保存按实际行步长和大小端读取像素。真正的全零、非有限深度及截断载荷仍会显示数据异常；合法深度恢复后，状态会自动恢复。此次修复和持续输入验证见 [测试报告](docs/TEST_REPORT.md#深度图步长修复补充验证2026-12-02)。

## 无硬件测试

```bash
./scripts/run.sh --demo
```

该模式自动选择未使用的本地 Master 端口，发布合成消息，窗口明确标记模拟。不会打开真实设备；不允许往已运行的 Master 注入模拟数据。

完整 ROS/GUI 测试（需要图形桌面/OpenGL 才能实际启动 RViz）：

```bash
./scripts/test.sh --rviz
# 测试真实外部驱动的复用（不会停止外部进程）：
./scripts/test.sh --real --rviz
# 设备已由用户释放时，测试自有驱动的独立启停：
./scripts/test.sh --owned --rviz
```

独立模拟发布器支持 --drop-after、--zero-depth、--depth32、--pc2。应仅在用户单独创建的测试 Master 上运行 tests/simulate_sensors.py，不要混入真实数据。也可在独立 Master 上用 rosbag play 回放现有 Image/Imu/CustomMsg；按录包实际话题配置订阅，模拟/回放验收不能替代实机验收。

## 打包、配置与卸载

```bash
./scripts/build_deb.sh
# 已完成编译时可使用：./scripts/build_deb.sh --skip-build
(cd dist && sha256sum -c SHA256SUMS)
sudo apt remove korey-ros-sdk
```

产物：dist/korey-ros-sdk_1.1.0_amd64.deb。安装程序在 /opt/korey-ros-sdk，命令在 /usr/bin，desktop 在 /usr/share/applications，窄范围 USB 规则在 /lib/udev/rules.d。安装树使用 catkin install space，不复制开发 devel space。入口自动加载 ROS、消息与共享库，不依赖原开发目录。

配置默认保存 ~/.config/korey-ros-sdk/settings.yaml（支持 XDG_CONFIG_HOME）；日志默认 ~/.local/state/korey-ros-sdk/每次会话/。卸载保留用户配置、日志及其他 ROS 工程。启动时无效 YAML 保留原文件，回退默认值并记录警告。

工程分层：gui 窗口；core 设备/ROS/进程/监控；ros_ws/src/sdk_cloud_converter C++ 转换与 launch；config 默认配置；scripts 构建入口；packaging DEB；tests 自动测试；docs 审计、依赖、测试及问题说明。

详细结果见 [测试报告](docs/TEST_REPORT.md)、[已知问题](docs/KNOWN_ISSUES.md) 和 [SDK 检查记录](docs/SDK_AUDIT.md)。
