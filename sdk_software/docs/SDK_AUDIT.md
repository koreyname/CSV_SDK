# 现有 SDK 检查与复用记录

检查日期：2026-12-02。开发前检查根 README、ASTRA_TIMESTAMP_ANALYSIS、THIRD_PARTY、packcing 发布说明及源码归档内打包脚本、catkin_ws bringup、两个驱动 CMake/package/launch/config/msg、MID360S SDK2 与会话脚本、vendor_assets、启动/PTP/迁移脚本。基线摘要保存在 build/original-files.json。

## 实际入口与参数

- start_sensors.sh：根据脚本目录加载 Noetic 和 catkin_ws/devel，前台 roslaunch sensor_bringup camera_lidar_imu.launch。相机可单独 enable_lidar:=false；雷达可 enable_camera:=false。
- 相机使用 astraproplus.launch 的独立 UVC RGB + OpenNI nodelet + rgbd_launch 处理链。640×480、30 Hz、mjpeg，USB VID 2bc5、RGB PID 050f、Depth PID 060f；bringup 预设 ir_mode=69。硬件深度配准默认 true，color_depth_synchronization=false；保持原默认时间戳、曝光与标定行为。
- 实际矫正 RGB 是 /camera/rgb/image_rect_color；配准深度是 /camera/depth_registered/image_raw（32FC1、米），另有 /camera/depth/image_raw（16UC1、毫米）。默认监控前两者以及 RGB/Depth camera_info。话题来自配置文件，可用于外部驱动映射。
- Livox 原始输入为 /livox/lidar CustomMsg 和 /livox/imu Imu。xfer_format=1、publish_freq=10、frame_id=livox_frame，IMU 标签采用已修改驱动的 imu_link。雷达和 IMU 在同一驱动内出流。
- 现有 C++ livox_custom_to_pointcloud2 输出 /livox/lidar_points。新节点复用该转换实现的 XYZI 布局，独立命名 sdk_custommsg_to_pointcloud2，输出 /sdk/lidar/pointcloud2；不会重复启动原转换节点，也不会改原输入类型。
- MID360s_config.json：主机 192.168.1.5，设备 192.168.1.124，主机 UDP 56101/56201/56301/56401/56501。GUI 只写自己的 JSON 副本，绝不改网卡或固件。

## 路径、进程与部署问题

现有入口已使用相对根目录，但依赖开发 devel space。mid360s.sh 通过 MID360S/tools/session.py 进行前台会话管理，包含子收割器、设备冲突检测和日志；GUI 借鉴其子进程回收方式，采用每项任务独立监督进程。直接调用 ROS 包和轻量 launch 适配层，不调用可能与外部会话切换/停止的 MID360S 会话入口。

start_ptp.sh 会 sudo、默认 eno1、启动 ptp4l/phc2sys，不适合无交互 GUI，故保留为独立可选命令，未执行。PTP 不参与连接判定。迁移 install_dependencies.sh 也使用 sudo；仅作为依赖依据，运行软件不会调用。

原 Astra ROS1 安装规则漏装 launch；Livox ROS1 安装规则漏装 config。scripts/stage_drivers.py 对 sdk_software 内的复制源码补充 install 规则，并规范化 dynamic_reconfigure 自动生成的枚举描述中的源文件路径；参数值和驱动逻辑保持原样。原始源码保持不变。SDK2 在本目录独立构建共享库，驱动使用该共享库；OpenNI2 使用随附 x64 版本而不是系统 OpenNI2 替代品。

packcing 是 korey_3DGS 算法软件，不能直接复用其包身份和算法依赖。本项目复用其“干净构建环境 → catkin install space → dpkg-shlibdeps → root-owner-group DEB → 校验和”的部署方法，未修改旧发布内容，未引入 SLAM 或重建算法。

原 udev 规则对广泛型号设置 MODE:=0666；本包只为本机已验证的两个 PID 提供 0660 + video + uaccess，不复制宽泛权限规则。若系统已有更早的 MODE:=0666 最终赋值规则，应由管理员核查原规则；本包不会编辑其他包或用户规则。

## 数据与时间边界

已阅读原时间戳审计的源码链路与结论：RGB stamp 当前是主机回调回退；Depth 有中值映射与原 -33 ms 偏移。软件保留这些现有行为，不把 host 接收时间减 stamp 称为真实延迟。连接/掉线用 time.monotonic，频率用滑动窗口；显示 stamp 与主机接收时间两个独立量。

原审计还记录过全零深度，所以 GUI 增加有效深度像素检测；有帧但无有效深度显示橙色。相机是按订阅开流的，正常订阅可能触发现有驱动内部的开流/自动控制；GUI 不发送动态配置服务、USB reset 或时间戳修正。

历史报告与 README 的相机到雷达临时外参和当前 launch 有差异。本软件只显示各设备原坐标系，不发布新的相机到雷达外参；RViz 用实际点云 frame_id，避免未经确认的安装变换。
