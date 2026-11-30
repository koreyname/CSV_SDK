# korey_3DGS

Multi-Sensor Fusion Localization and  
Dense 3D Reconstruction System

Author: korey  
Created: 2026-11-30  
Version: 1.0.0  
Platform: Ubuntu 20.04 / ROS Noetic

本项目将本机已安装的 FAST-LIO2、Livox 修改版 LIO-SAM、Astra Pro Plus 和 RTAB-Map 集成到同一个启动入口。定位由 LiDAR 和内置 IMU 完成；RTAB-Map 按 RGB-D 消息的真实时间从 TF 查询六自由度相机位姿，生成彩色稠密点云及数据库。当前阶段提供重建与后续 3DGS 数据接口，不包含高斯训练、CUDA 安装或语义分割模型。

## 快速使用

本包位于 `ROS_SDK/catkin_ws/src/korey_3DGS`，Catkin 包名为 `korey_3dgs`。在新终端运行：

```bash
cd /home/korey/my_work/ROS_SDK/catkin_ws
catkin_make --pkg korey_3dgs -j2
source devel/setup.bash
rosrun korey_3dgs start_reconstruction.py --validate
roslaunch korey_3dgs reconstruction.launch
```

默认 `config/system.yaml`：实时传感器 + FAST-LIO2 + 小物体模式 + RViz；额外回环、邻边配准、全局优化、雷达点云融合均关闭。实际建图前按 [标定说明](docs/calibration.md) 核实原始标定坐标定义，当前数值保留且会报警。

```bash
roslaunch korey_3dgs reconstruction.launch config_file:=/实际路径/system.yaml
rosrun korey_3dgs check_system.py
rosrun korey_3dgs check_system.py --static
rosrun korey_3dgs export_cloud.py --help
```

只需改 `system.yaml` 的 `localization.backend` 为 `fastlio` 或 `liosam`；运行器自动发现对应独立工作空间的源码包及已编译可执行文件。未安装的后端会在启动前报错，不会偷偷启动另一种算法。

运行时启动器监听 `/rtabmap/info`。当前帧成功接受全局回环（`loopClosureId > 0`）时，启动终端打印 `Loopdetect: refId=256 loopClosureId=48`，其中 `refId` 是当前关键帧 ID，`loopClosureId` 是匹配的历史关键帧 ID；数字不是累计次数。普通帧不打印，打开旧数据库也不会重播历史回环日志。`--validate` 只检查配置，不启动该监听。

## 系统与硬件

```mermaid
flowchart LR
  L[Livox MID360S CustomMsg + 内置 IMU] --> P[FAST-LIO2 或 LIO-SAM]
  P --> T[按消息时间发布的 TF]
  E[extrinsics.yaml] --> T
  C[Astra Pro Plus RGB + Registered Depth + CameraInfo] --> R[RTAB-Map]
  T --> R
  R --> D[数据库与彩色稠密点云]
  D --> X[PLY / PCD / 相机轨迹 / RGB-D 关键帧]
```

LiDAR 刚性安装在相机上方，MID360S 内置六轴 IMU。RGB/Depth 默认 640×480、30Hz，点云 10Hz。相机内参以运行中的 CameraInfo 为准。本地驱动 IMU 加速度保留设备的 g 单位；本地 FAST-LIO 初始化会按重力归一化，LIO-SAM 的 `imuType=0` 会乘 `imuGravity`，不能在输入处再乘一次。

依赖：ROS Noetic、catkin、rospy、tf/tf2、rosbag、NumPy、PyYAML、OpenCV/cv_bridge、Astra、livox_ros_driver2、rgbd_launch、RTAB-Map 0.21.13 及其 `rtabmap-export`。定位后端沿用 `FAST_LIO_WS/devel` 或 `LIO_SAM_WS/devel` 的现有构建；没有修改算法核心。维护者邮箱来自本机 Git 配置。

## 目录与配置

```text
korey_3DGS/
├── CMakeLists.txt / package.xml / setup.py
├── launch/       reconstruction、sensors、fastlio、liosam、rtabmap
├── config/       system、sensors、extrinsics、两种定位、rtabmap、三种模式
├── scripts/      启动、TF、诊断、导出、时间补偿、受控 bag 回放
├── src/korey_3dgs/   配置、矩阵、运行时、诊断、导出共享模块
├── rviz/reconstruction.rviz
├── docs/         架构、配置、标定、排障、本地审计、测试结果
└── tests/        单元测试与显式启动的真实 bag 集成测试
```

配置覆盖顺序：**算法现有默认配置 → 本包公共配置 → 重建模式 → system.yaml/overrides**。外参、消息格式和避免重复 TF 的约束不允许通过覆盖绕开；遇到冲突直接报错。所有系统开关都映射到真实参数或进程启动条件。启动时会在数据库旁保存 `.session-时间.yaml`，记录实际参数、外参、话题及 bag 预检结果。

| 文件 | 功能 |
|---|---|
| `config/system.yaml` | 定位后端、live/bag、模式、回环/优化、可视化、数据库和回放 |
| `config/sensors.yaml` | 相机模式、Livox JSON、真实话题、帧、时间补偿及诊断阈值 |
| `config/extrinsics.yaml` | 唯一 Camera-LiDAR / LiDAR-IMU 外参，米/弧度 |
| `config/fastlio.yaml`, `config/liosam.yaml` | 现有已运行配置位置及集成层覆盖 |
| `config/rtabmap.yaml` | `topics` 同步输出话题、`ros` 节点参数、`core` 核心参数、`online` 显示、`export` 离线导出 |
| 三种 profile YAML | 关键帧密度、在线体素和离线采样配置 |

详细参数、覆盖例子和特殊约束见 [configuration.md](docs/configuration.md)。

## 实际话题与 TF

| 数据 | 默认话题 |
|---|---|
| LiDAR，两个后端均订阅 CustomMsg | `/livox/lidar` |
| 原始 IMU | `/livox/imu` |
| RGB | `/camera/rgb/image_rect_color` |
| 已配准且矫正的 Depth | `/camera/depth_registered/hw_registered/image_rect_raw` |
| RGB 内参 | `/camera/rgb/camera_info` |
| FAST-LIO 位姿 / 轨迹 | `/Odometry` / `/path` |
| LIO-SAM 高频融合位姿 / 建图轨迹 | `/odometry/imu` / `/lio_sam/mapping/path` |
| 彩色稠密点云 / 优化轨迹 | `/rtabmap/cloud_map` / `/rtabmap/mapPath` |

默认深度话题与任务中的参考 `/camera/depth_registered/image_raw` 不同：本机已有 bag 确认提供上表的 `32FC1` 米制深度。本地驱动将浮点输出 `depth/image` 重映射为 `depth_registered/image_raw`，因此这里的 image_raw 也是 `32FC1`，不能按名称认定为16位或未配准。`depth/image_raw` 才是本机驱动的16位毫米输出，但硬件配准开启时它也来自同一条已配准深度流。两种 image_raw 均不等同于保证未配准的原始深度。建图需要与RGB处于同一目标投影几何的深度，录包则建议同时保留驱动输出、处理结果及各自CameraInfo；详见 [相机几何审计](docs/calibration.md#相机图像与内参的补充审计)。

原始相机输入通过 `config/sensors.yaml/topics` 修改。RTAB-Map 实际接收本包同步后的 RGBDImage，其话题由 `config/rtabmap.yaml/topics/rgbd_image` 配置，默认 `/korey_3dgs/rgbd`；LiDAR 辅助融合的对齐点云由同文件 `topics/scan_cloud` 配置。发布端、建图节点和GUI共用这些值，修改后重新启动统一 launch。完整映射及 YAML 示例见 [配置说明](docs/configuration.md#相机与时间)。

FAST-LIO 基准树：

```text
map -> camera_init -> body(IMU) -> camera_link -> livox_frame -> imu_link
                                      ├-> camera_rgb_frame -> camera_rgb_optical_frame
                                      └-> camera_depth_frame -> camera_depth_optical_frame
```

LIO-SAM 基准树：

```text
map -> odom -> livox_frame -> camera_link -> RGB/Depth 及 optical frames
         │          └-> imu_link
         └-> lidar_link  （本地 mapping 源码的独立扫描时刻 LiDAR 位姿分支）
```

关闭全局优化时 `map -> camera_init/odom` 是本包静态单位变换；启用时该边只由 RTAB-Map 发布。LIO-SAM IMU 节点的 TF 先发布到隔离话题，仅透传 `odom -> livox_frame`；旧 URDF 不启动。bag 的所有旧动态 TF 和安装外参均不回放，只复用相机内部静态 TF。详见 [architecture.md](docs/architecture.md)。

`T_A_B` 将 B 中的点变换到 A。当前数值定义为 `T_camera_lidar` 和 `T_lidar_imu`。FAST-LIO 的 `body` 是 IMU，因此 `T_body_camera = inverse(T_lidar_imu) × inverse(T_camera_lidar)`。LIO-SAM TF 为 LiDAR，因此使用 `T_lidar_camera = inverse(T_camera_lidar)`。完整 SE(3) 逆包含 `-Rᵀt`，不对平移和欧拉角简单取负。

## 扫描操作

小物体：选择 `small_object`，固定物体，手持传感器缓慢绕行，保持相机有足够有效深度和场景纹理；先静止数秒让 IMU 初始化，再从多个高度覆盖表面。物体转台会破坏“静态场景+外部位姿”的假设，不能只转物体而保持传感器静止。

大物体：选择 `large_object`，保持相邻视角明显重叠，沿物体外围缓慢平移并补扫顶部/凹面，避免快速转动和透明反光表面。定位地图体素与彩色重建体素分别配置，不为了提高 RGB-D 细节随意改已验证的定位滤波参数。

室内：选择 `indoor_scene`，先做关闭回环的基准记录；再在新的数据库中开启 `enable_loop_closure` 与 `enable_graph_optimization` 对比。走廊保留可辨识结构并平稳回到已有视角。室内模式不会自动打开回环，所有开关仍由 system.yaml 控制。LiDAR 点云辅助融合属于额外实验，先验证纯 RGB-D 稠密建图。

2mm/5mm/20mm 导出体素表示采样间距，不表示 Astra 的测量精度。不能从只有粗分辨率保存图像的旧数据库恢复真实高分辨率。

## 离线回放与保存

修改 system.yaml：

```yaml
system: {input_mode: bag, use_sim_time: true}
playback:
  bag_path: /home/korey/my_work/FAST_LIO_WS/data/fastlio_cusmsg.bag
  rate: 0.5
  pause: false
database:
  path: ~/maps/korey_3DGS/bag_fastlio.db
  overwrite: false
```

同一启动命令自动完成 `rosbag play --clock`，不启动设备。bag 必须包含 RGB、Registered Depth、CameraInfo、CustomMsg、IMU；`3DGS_WS/data/object_01/gs_input.bag` 只有 RGB/CameraInfo/Odometry，缺少深度与定位原始数据，因此会拒绝启动。PointCloud2 bag 不能直接用于本地这两个 CustomMsg 后端。

正常 Ctrl+C 退出让 RTAB-Map 关闭并保存数据库。`overwrite: false` 会继续已有数据库；`true` 也会先重命名备份（包括 SQLite sidecar），不会删除原数据库。继续数据库可能产生新 session；需要重新对齐先前地图时应显式启用回环/优化，关闭回环的不同扫描实验请使用不同数据库。不要 `kill -9`。

录制原始数据可使用：

```bash
rosbag record -O scan.bag /livox/lidar /livox/imu \
  /camera/rgb/image_rect_color /camera/depth_registered/hw_registered/image_rect_raw \
  /camera/rgb/camera_info /tf /tf_static
```

## 点云与后续 3DGS 数据导出

```bash
rosrun korey_3dgs export_cloud.py --database ~/maps/korey_3DGS/reconstruction.db \
  --output ~/maps/korey_3DGS/export_01 --format both
```

输出目录必须不存在。脚本锁定数据库并通过 SQLite backup 创建一致性副本，官方导出只访问副本。默认导出 `map_cloud.ply`、保留 RGB 的 `map.pcd`、关键帧 RGB/深度/内参、`map_camera_poses.txt`、`raw_camera_poses.txt`、按 ID 对应的 `dataset.json` 和日志。Camera-to-World 是光学相机到世界，World-to-Camera 为其完整逆；原始轨迹来自数据库保存的外部里程计位姿，优化轨迹来自选定的优化策略。默认读取数据库旁最新 session 快照，避免重新标定后错误描述旧库的外参。

`rtabmap-export` 的 RGB 为重新编码 JPEG，Depth PNG 为 uint16 毫米；数据库保存前仍可保留原分辨率和浮点深度。若需真正无损原始图像和浮点深度：

```bash
rosrun korey_3dgs export_cloud.py --database /实际路径/reconstruction.db \
  --output /实际路径/export_original --source-bag /实际路径/scan.bag
```

建图时的 RGB-D 同步器将实际 RGB/Depth/CameraInfo 时间记录在数据库旁 `.rgbd_times.csv`。脚本据此精确提取原 bag 中的对应帧，RGB 保存无损 PNG，浮点深度保存 NPY；不会用最近深度帧猜测同步结果。保管数据库时也请保留此时间记录和 `.session-*.yaml`。缺少同步记录的旧库仍可导出数据库图像/点云，但不能声称原始深度配对已经确认。这是数据库关键帧的对应原始图像，完整视频流由 bag 保留。

## 验证与排障

```bash
catkin_make run_tests_korey_3dgs -j2
catkin_test_results build/test_results/korey_3dgs
rosrun korey_3dgs check_system.py --json /tmp/korey_diagnostics.json
```

诊断检查节点、消息类型/频率、frame_id、CameraInfo、深度单位、RGB/Depth 时间差、历史图像 TF、时间覆盖、TF 发布冲突、关键帧、点云和参数。刚启动时 IMU 尚未初始化的图像不具备历史定位，短暂报警应结合后续观测判断；不会回退到最新 TF。

实际检查和测试范围见 [local_audit.md](docs/local_audit.md)、[test_report.md](docs/test_report.md)。常见问题见 [troubleshooting.md](docs/troubleshooting.md)。未来 3DGS/实例分割/语义地图可消费 `dataset.json`、光学位姿、无损原始帧和初始化彩色点云，不需要改动定位核心。
