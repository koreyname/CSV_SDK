# korey_3DGS 配置参数说明

本目录是多传感器定位与 RGB-D 稠密重建的配置入口。本文逐项说明目录中 9 个 YAML 文件的参数、单位、作用及覆盖关系，依据本包配置解析器、启动脚本、本地传感器/定位源码和 RTAB-Map 0.21.13 接口整理。

表格中的“文件值”为编写本文时的配置快照（2026-11-30），不是第三方算法的默认值；修改 YAML 后以启动器解析出的有效配置为准。参数路径中的 `.` 表示 YAML 层级，`Rtabmap/DetectionRate` 等名称中的 `/` 是参数名的一部分。

## 1. 从哪里开始

### 1.1 文件用途

| 文件 | 主要用途 | 什么时候修改 |
|---|---|---|
| [system.yaml](system.yaml) | 输入模式、定位后端、场景、回环、窗口、数据库及 bag 回放。 | 日常运行首先修改它。 |
| [sensors.yaml](sensors.yaml) | 相机模式、雷达驱动、原始话题、坐标系、时间补偿和诊断阈值。 | 更换设备、bag 话题不同或有时间标定结果时。 |
| [extrinsics.yaml](extrinsics.yaml) | Camera–LiDAR 与 LiDAR–IMU 安装外参及标定确认状态。 | 获得经过验证的新外参时。 |
| [fastlio.yaml](fastlio.yaml) | FAST-LIO 原配置/工作空间位置、输出接口和集成层参数。 | 使用 FAST-LIO 或迁移工作空间时。 |
| [liosam.yaml](liosam.yaml) | LIO-SAM 原配置/工作空间位置、输出接口和集成层参数。 | 使用 LIO-SAM 或迁移工作空间时。 |
| [rtabmap.yaml](rtabmap.yaml) | 同步输出话题、RTAB-Map 建图、在线地图与离线导出参数。 | 调整同步、重建范围、地图密度和导出时。 |
| [small_object.yaml](small_object.yaml) | 小物体场景覆盖值。 | 小物体扫描时调整密度和资源消耗。 |
| [large_object.yaml](large_object.yaml) | 大物体场景覆盖值。 | 大物体扫描时调整密度和资源消耗。 |
| [indoor_scene.yaml](indoor_scene.yaml) | 室内场景覆盖值。 | 房间/走廊扫描时调整密度和资源消耗。 |

### 1.2 运行与检查命令

```bash
cd /home/korey/my_work/ROS_SDK/catkin_ws
source /opt/ros/noetic/setup.bash
source devel/setup.bash

# 先检查配置、bag、依赖节点和生成的 launch，不启动传感器/建图节点
rosrun korey_3dgs start_reconstruction.py --validate

# 使用本目录的 system.yaml 启动
roslaunch korey_3dgs reconstruction.launch
```

ROS 包名是 `korey_3dgs`。首次使用或脚本尚未编译安装时，在工作空间运行 `catkin_make --pkg korey_3dgs -j2`，随后重新 `source devel/setup.bash`。

指定另一份系统配置：

```bash
roslaunch korey_3dgs reconstruction.launch config_file:=/绝对路径/system.yaml
rosrun korey_3dgs start_reconstruction.py --config-file /绝对路径/system.yaml --validate
```

YAML 修改后重新启动统一 launch。正常按 `Ctrl+C` 结束，让 RTAB-Map 关闭并保存数据库。

### 1.3 bag 路径在哪里设置

在 `system.yaml` 的 `playback.bag_path` 设置。本文最后核对时，输入模式是 `bag`、`use_sim_time: true`，路径为：

```yaml
bag_path: /home/korey/my_work/FAST_LIO_WS/data/mapping_20261129_175957.bag
```

建议填写以 `/` 开头的绝对路径。若目标是桌面上的另一个文件，可修改为：

```yaml
bag_path: /home/korey/Desktop/odom_run007.bag
```

`home/korey/...` 缺少前导 `/`，会被解释为相对于 `system.yaml` 所在目录的路径。更换 bag 后先运行 `--validate` 检查；本文中的路径说明不代表已经检查 bag 文件存在或其内容满足要求。

## 2. 配置如何生效

### 2.1 覆盖顺序

定位后端读取 `fastlio.yaml` 或 `liosam.yaml` 的 `source` 原配置，然后依次应用本包的 `parameters`、所选场景文件中的对应算法分组、`system.yaml` 的 `overrides`。RTAB-Map 按 `rtabmap.yaml` → 所选场景文件的 `rtabmap` → `overrides.rtabmap` 合并；传感器按 `sensors.yaml` → `overrides.sensors` 合并。

最后，启动器根据输入模式、系统开关、坐标系和外参派生受约束参数。下表列出主要关系，覆盖配置不能绕过这些规则。

| 配置来源 | 最终行为 |
|---|---|
| `system.input_mode`、`system.use_sim_time` | `bag` 必须配 `true`；`live` 必须配 `false`。 |
| `reconstruction.enable_loop_closure: false` | 强制 `Rtabmap/LoopThr=1.0`；若同时打开 Proximity 检测则报错。 |
| `reconstruction.enable_graph_optimization: false` | 强制 `Optimizer/Iterations=0`，发布静态单位变换 `map → 定位世界系`。 |
| `reconstruction.enable_neighbor_refining` | 决定 `RGBD/NeighborLinkRefining`。 |
| `reconstruction.use_lidar_cloud` | 决定 `subscribe_scan_cloud`，以及 `Grid/Sensor=1` 或 `2`。 |
| 本包 RGB-D 同步链路 | 最终强制 `subscribe_depth=false`、`subscribe_rgb=false`、`subscribe_rgbd=true`。 |
| 开启 LiDAR 辅助融合 | 输入同步器仍使用配置的 RGB-D 同步策略；RTAB-Map 对同步输出的 RGBDImage/扫描强制使用精确同步。 |
| `localization.liosam_loop_closure` | 最终覆盖 LIO-SAM 的 `lio_sam.loopClosureEnableFlag`。 |
| `sensors.yaml` 中的话题/坐标系及 `extrinsics.yaml` | 派生后端输入、RTAB-Map frame 参数、静态 TF 和后端外参。 |

例如，选择 `small_object` 时，在 `rtabmap.yaml` 中单独修改 `core.Grid/CellSize` 会被 `small_object.yaml` 的同名项覆盖。应修改场景文件，或在 `system.yaml/overrides.rtabmap.core` 中覆盖。

### 2.2 路径、类型与单位

| 项目 | 规则 |
|---|---|
| `$(work)` | 本机解析为 `/home/korey/my_work`；依据包所在目录推导，不是任意 ROS launch 替换表达式。 |
| `~`、环境变量 | 配置解析器支持用户目录和环境变量展开，例如 `~/maps/scan.db`、`${HOME}/maps/scan.db`。 |
| `database.path`、`playback.bag_path`、`files.*` 的相对路径 | 相对于实际选用的 `system.yaml` 所在目录。 |
| 后端的 `source/package_path/prefix_path` | 相对路径基于相应的 `fastlio.yaml` 或 `liosam.yaml` 所在目录。 |
| `lidar.config` | 相对路径基于相应的 `sensors.yaml` 所在目录。 |
| 布尔值 | 使用 `true`、`false`，不要写成字符串 `"true"`、`"false"`。 |
| 一般单位 | 长度为米（m），时间为秒（s），频率为 Hz；旋转通常为弧度（rad），`online.map_filter_angle` 特别使用度（deg）。 |
| ROS 话题/坐标系 | 原始话题应为 `/` 开头的绝对话题名；frame 名不可带前导 `/` 或空格，各传感器 frame 不得重名。 |
| 配置字段 | 未知字段、错误类型及冲突配置会报错。RTAB-Map 核心字段还会核对本机安装版本。 |

## 3. system.yaml：系统入口

### 3.1 输入、定位与重建

| 参数 | 文件值 | 含义、取值与影响 |
|---|---|---|
| `system.input_mode` | `bag` | `live` 启动本包管理的设备驱动；`bag` 预检并自动回放 bag，不启动采集设备。 |
| `system.use_sim_time` | `true` | 是否使用 ROS 仿真时钟 `/clock`；与输入模式必须匹配。 |
| `localization.backend` | `fastlio` | 定位后端，只能是 `fastlio` 或 `liosam`；两者均要求本地 Livox `CustomMsg` 输入。 |
| `localization.liosam_loop_closure` | `false` | 是否开启 LIO-SAM 自身回环，仅选择 LIO-SAM 时有作用。独立于 RTAB-Map 回环开关。 |
| `reconstruction.profile` | `small_object` | 选取 `small_object`、`large_object` 或 `indoor_scene` 对应文件。主要覆盖关键帧密度、在线采样和离线导出。 |
| `reconstruction.enable_loop_closure` | `false` | RTAB-Map 回环总开关。关闭时强制回环阈值为 `1.0`；开启后采用配置的阈值。 |
| `reconstruction.enable_graph_optimization` | `false` | RTAB-Map 全局位姿图优化开关。开启后允许优化并由 RTAB-Map 发布地图到定位世界系的修正 TF。 |
| `reconstruction.enable_neighbor_refining` | `false` | 用 `Reg/Strategy` 选定的配准方法细化相邻关键帧之间的约束，增加计算量。 |
| `reconstruction.use_lidar_cloud` | `false` | 将定位后端去畸变点云对齐到 RGB 时刻，辅助 RTAB-Map 地图/配准。关闭后 LiDAR 和 IMU 仍用于定位。 |

回环、图优化、邻边细化是三个不同开关。若需要回环后的全局轨迹修正，通常同时开启 `enable_loop_closure` 和 `enable_graph_optimization`。选择场景文件不会自动开启它们。LIO-SAM 自身回环由单独开关控制。

### 3.2 驱动、窗口与数据库

| 参数 | 文件值 | 含义、取值与影响 |
|---|---|---|
| `sensors.enable_camera` | `true` | `live` 模式是否由本包启动相机驱动及相机内部静态 TF。关闭表示改由外部节点提供所需相机数据与 TF；不取消 RGB-D 输入要求。 |
| `sensors.enable_lidar` | `true` | `live` 模式是否由本包启动 Livox 驱动及显示用点云转换节点。关闭后仍需外部提供 LiDAR/IMU。bag 模式由回放提供数据。 |
| `visualization.rviz` | `true` | 是否启动 RViz 窗口。无图形界面运行时可关闭。 |
| `visualization.rtabmap_viz` | `false` | 是否启动 RTAB-Map 可视化界面。 |
| `visualization.show_lidar_map` | `true` | 生成的 RViz 配置中是否启用 LiDAR 地图显示；不控制定位算法是否运行。 |
| `visualization.show_rgbd_map` | `true` | 生成的 RViz 配置中是否启用 RGB-D 地图显示。 |
| `database.path` | `~/maps/korey_3DGS/reconstruction.db` | RTAB-Map 数据库路径，必须以 `.db` 结尾；目录在启动建图时创建。不同扫描实验可使用不同路径。 |
| `database.overwrite` | `false` | `false` 打开/继续已有数据库；`true` 先将旧库及 SQLite 辅助文件、同步时间记录重命名备份，再建新库。继续旧库可能创建新 session。 |

数据库旁会生成 `.session-*.yaml` 有效配置快照和 `.rgbd_times.csv` 原始同步时间记录，后续导出应一并保留。仅继续旧数据库并不保证新扫描已与旧地图对齐。

### 3.3 bag 回放

| 参数 | 文件值 | 含义、单位与范围 |
|---|---|---|
| `playback.bag_path` | `/home/korey/my_work/FAST_LIO_WS/data/mapping_20261129_175957.bag` | 输入 bag 文件路径，bag 模式必填。建议使用绝对路径；相对路径基于系统配置所在目录，详见第 1.3 节。 |
| `playback.rate` | `1.0` | 回放倍率，解析器要求 `>=0.001`；`1.0` 为原速，`0.5` 为半速。处理跟不上时可降低。 |
| `playback.pause` | `false` | 是否以暂停状态启动 `rosbag play`。 |
| `playback.start` | `0.0` | 从 bag 起点跳过的秒数，必须 `>=0` 且小于 bag 总时长。不是 UNIX 时间戳。 |
| `playback.duration` | `0.0` | 回放持续秒数，`>=0`；`0` 不附加时长限制，播放选定起点之后的剩余内容。 |
| `playback.startup_delay` | `3.0` | 开始回放前的等待秒数，`>=0`，留给节点建立订阅。 |
| `playback.shutdown_on_finish` | `false` | `false` 回放结束后保持节点和地图显示，按 `Ctrl+C` 退出；`true` 等待排空后自动结束统一运行。 |
| `playback.drain_seconds` | `5.0` | bag 播完后为队列处理保留的墙钟秒数，`>=0`。数据多或处理慢时需增加。 |
| `playback.timestamps_already_compensated` | `false` | 标记 bag 时间戳是否已补偿；为 `true` 且 `sensors.yaml/time_offsets` 存在非零值时拒绝重复补偿。此项自身不修改时间戳。 |

bag 模式自动带 `--clock`，只回放配置的五类传感器输入。旧动态 TF、旧定位结果和旧安装外参被隔离；经预检的相机内部静态 TF 会单独复用。

### 3.4 替换文件与最终覆盖

| 参数 | 文件值 | 含义 |
|---|---|---|
| `files` | `{}` | 替换公共配置文件或场景目录的字典；空字典使用包内文件。允许的键见下表。 |
| `overrides` | `{}` | 最后应用的参数覆盖字典。支持 `sensors`、`rtabmap`、`fastlio`、`liosam` 分组。系统总开关仍直接写在 `system.yaml` 对应分组。 |

`files` 支持的全部键如下，虽然当前为空，仍可按需填写：

| 可选参数 | 作用 |
|---|---|
| `files.sensors` | 替换 `sensors.yaml` 的文件路径。 |
| `files.extrinsics` | 替换 `extrinsics.yaml` 的文件路径。 |
| `files.fastlio` | 替换 FAST-LIO 集成配置文件。 |
| `files.liosam` | 替换 LIO-SAM 集成配置文件。 |
| `files.rtabmap` | 替换 RTAB-Map 公共配置文件。 |
| `files.profiles` | 场景配置所在目录；启动器在其中读取 `<profile>.yaml`。它是目录路径。 |

`overrides.sensors` 与 `overrides.rtabmap` 使用对应文件的层级；`overrides.fastlio` 与 `overrides.liosam` 直接使用算法参数树，不嵌套一层 `parameters`。外参只能在选用的 `extrinsics.yaml` 中修改，不能在后端参数或 overrides 中重复定义。

示例：只替换相机输入配置，并让最终在线体素为 1 cm、导出体素为 5 mm：

```yaml
files:
  sensors: /绝对路径/sensors.yaml
overrides:
  rtabmap:
    core:
      Grid/CellSize: 0.01
    export:
      voxel: 0.005
```

## 4. sensors.yaml：设备、输入、坐标系和时间

### 4.1 相机 camera

这些设备参数主要用于 `live` 模式。bag 模式不会改变已经录入图像的分辨率、帧率或相机内参。

| 参数 | 文件值 | 含义、单位与影响 |
|---|---|---|
| `camera.namespace` | `camera` | 相机命名空间，决定驱动话题和内部 frame 命名。须与 `frames.camera`、`frames.rgb_optical` 及外参 frame 一致。 |
| `camera.device_id` | `'#1'` | OpenNI 深度设备选择标识，`#1` 表示第一台；与独立 UVC RGB 设备序号分开。`#` 开头需加引号。 |
| `camera.uvc_index` | `0` | 独立 UVC RGB 设备的整数序号，传给 `camera_node` 的 `index`。多台设备时按实际枚举选择。 |
| `camera.rgb.width` | `640` | RGB 图像宽度，正整数，像素。 |
| `camera.rgb.height` | `480` | RGB 图像高度，正整数，像素。 |
| `camera.rgb.fps` | `30` | RGB 请求帧率，正整数，Hz；实际频率需运行时检查。 |
| `camera.depth.width` | `640` | 深度图宽度，正整数，像素；与高度、帧率一起转换成 Astra 模式编号。 |
| `camera.depth.height` | `480` | 深度图高度，正整数，像素。 |
| `camera.depth.fps` | `30` | 深度请求帧率，正整数，Hz；组合必须能在本地 Astra 模式表中确认。 |
| `camera.ir_mode` | `69` | IR 模式编号，整数 `1..70`。本机 `69` 对应 `640×480@30`，已有 `68` 硬件报错记录。 |
| `camera.depth_registration` | `true` | 启用深度向 RGB 几何配准。本集成要求 `true`，否则解析配置时报错。 |
| `camera.color_depth_synchronization` | `false` | 请求 Astra 驱动的颜色/深度同步能力；独立 UVC RGB 不保证因此得到硬件同步，本包仍执行消息时间同步。 |
| `camera.rgb_camera_info_url` | `''` | RGB 标定文件 URL，例如 `file:///绝对路径/rgb.yaml`；空值使用驱动实际提供的 CameraInfo。内参须匹配实际分辨率和矫正状态。 |
| `camera.depth_camera_info_url` | `''` | 深度标定文件 URL；空值使用驱动内参。它不替代原始 RGB CameraInfo 输入话题设置。 |
| `camera.video_mode` | `mjpeg` | UVC 视频格式。驱动支持 `uncompressed/compressed/yuyv/uyvy/rgb/bgr/mjpeg/gray8`，设备也须支持选定模式。 |
| `camera.timestamp_method` | `start` | 传给 UVC 驱动的时间戳选项。配置枚举为 `pub/start/stop/hostrcpt`；本地回调实际直接读取 `capture_time`，为零才回退 `ros::Time::now()`，未按该选项分支，不能仅修改它就认定时间源已切换。 |

改变 RGB/Depth 模式后，应核对实际图像尺寸、CameraInfo、深度配准及帧率。`camera.namespace: camera` 对应机身 frame `camera_link`、RGB 光学 frame `camera_rgb_optical_frame`；改命名空间时需同步维护相关配置。

### 4.2 雷达 lidar

| 参数 | 文件值 | 含义、单位与影响 |
|---|---|---|
| `lidar.config` | `$(work)/ROS_SDK/livox_ros_driver2/config/MID360s_config.json` | Livox 驱动网络/设备 JSON 文件。实时模式启动前会检查文件存在；IP 等网络设置在该 JSON 内。 |
| `lidar.publish_freq` | `10.0` | 点云发布频率，Hz，要求 `>=0.1`；不控制内置 IMU 的采样频率。 |
| `lidar.xfer_format` | `auto` | 允许 `auto` 或整数 `1`，两种都派生为 Livox `CustomMsg=1`。当前两后端需要逐点时间，不接受普通 XYZI/PointCloud2 替代原始定位输入。 |

### 4.3 坐标系 frames

| 参数 | 文件值 | 含义 |
|---|---|---|
| `frames.camera` | `camera_link` | 相机机身坐标系，本项目约定 x 前、y 左、z 上；与光学坐标系不同。 |
| `frames.lidar` | `livox_frame` | LiDAR 坐标系，也是 LIO-SAM 主要位姿分支的传感器 frame。 |
| `frames.imu` | `imu_link` | 内置 IMU 坐标系。FAST-LIO 的固定 `body` 分支对应 IMU 位姿。 |
| `frames.rgb_optical` | `camera_rgb_optical_frame` | RGB 光学坐标系，常规约定 x 右、y 下、z 前；输入 RGB/已配准深度需满足一致的投影几何。 |
| `frames.map` | `map` | 全局地图 frame，也是生成的 RViz 固定坐标系。 |

帧名需与消息的 `header.frame_id`、驱动内部 TF 和 `extrinsics.yaml` 一致。FAST-LIO 的 `camera_init/body` 为本地源码固定名，不能仅在 YAML 中随意重命名；也要避免与 `lidar_link` 等后端分支冲突。

### 4.4 原始输入话题 topics

| 参数 | 文件值 | 消息类型与含义 |
|---|---|---|
| `topics.lidar` | `/livox/lidar` | `livox_ros_driver2/CustomMsg`，用于定位的原始 LiDAR 数据，包含逐点时间。 |
| `topics.imu` | `/livox/imu` | `sensor_msgs/Imu`，用于定位的原始 IMU 数据。 |
| `topics.rgb` | `/camera/rgb/image_rect_color` | `sensor_msgs/Image`，矫正后的彩色图像输入。 |
| `topics.depth` | `/camera/depth_registered/hw_registered/image_rect_raw` | `sensor_msgs/Image`，与 RGB 投影几何对应的配准深度；本机现有 bag 中为 `32FC1` 米制图像。 |
| `topics.camera_info` | `/camera/rgb/camera_info` | `sensor_msgs/CameraInfo`，对应 RGB 图像尺寸/投影的内参，供 RGB-D 组合包使用。 |

五类输入话题不能互相重名。bag 中名称不同时改这里；还需确认消息类型、frame、图像几何及时间域，不能只改名称。本机驱动的 `depth_registered/image_raw` 名称下实际可为 `32FC1` 米制输出；`16UC1` 深度通常以毫米计，不能从 `image_raw` 名称推断编码或是否已配准。详见[标定与相机几何说明](../docs/calibration.md)。

`rtabmap.yaml/topics` 配置的是同步后的输出话题，两处用途不同。

### 4.5 时间补偿 time_offsets

补偿规则是 `新时间戳 = 原 header.stamp + offset`，单位秒；允许正、负有限数值。`0.0` 不创建相应补偿 relay。偏移必须有时间标定依据，传输延迟不能直接等同于传感器曝光偏差。

| 参数 | 文件值 | 作用 |
|---|---|---|
| `time_offsets.rgb` | `0.0` | RGB 时间补偿；同一偏移也用于 RGB CameraInfo。 |
| `time_offsets.depth` | `0.0` | 深度图时间补偿。 |
| `time_offsets.lidar` | `0.0` | LiDAR 时间补偿，同时调整 CustomMsg 的 `header.stamp` 和 `timebase`，保留逐点 `offset_time`。 |
| `time_offsets.imu` | `0.0` | IMU 时间补偿。FAST-LIO 原配置中的 LiDAR–IMU 时间偏移仍会生效，需避免重复补偿同一误差。 |

非零补偿将输出到 `/korey_3dgs/compensated/<channel>`，启动器自动使用补偿话题。相机驱动自身的 color/depth/IR 时间补偿由本包设为零。已补偿 bag 应如实设置 `playback.timestamps_already_compensated`，避免再叠加偏移。

### 4.6 诊断 diagnostics

这些参数只影响 `check_system.py` 的检测窗口和判断，不调整传感器频率，也不控制 RGB-D 同步器。最低频率按消息 `header.stamp` 计算的频率判断，报告同时列出墙钟到达频率；降低 bag 回放倍率会降低墙钟频率，但不改变消息时间戳间隔对应的频率。

| 参数 | 文件值 | 含义、单位与范围 |
|---|---|---|
| `diagnostics.duration` | `12.0` | 诊断采集窗口，墙钟秒，要求 `>=0.001`；bag 暂停不会让检测无限等待。 |
| `diagnostics.minimum_hz.rgb` | `5.0` | RGB 最低期望频率，Hz，`>=0`。 |
| `diagnostics.minimum_hz.depth` | `5.0` | 深度最低期望频率，Hz，`>=0`。 |
| `diagnostics.minimum_hz.camera_info` | `5.0` | CameraInfo 最低期望频率，Hz，`>=0`。 |
| `diagnostics.minimum_hz.lidar` | `5.0` | LiDAR 最低期望频率，Hz，`>=0`。 |
| `diagnostics.minimum_hz.imu` | `50.0` | IMU 最低期望频率，Hz，`>=0`。 |
| `diagnostics.minimum_hz.odometry` | `3.0` | 所选后端 Odometry 最低期望频率，Hz，`>=0`。 |
| `diagnostics.max_rgb_depth_delta` | `0.05` | RGB 与最近深度采样的最大允许时间差，秒，要求 `>=0.000001`；超出产生诊断警告。 |
| `diagnostics.tf_timeout` | `0.2` | 历史图像 TF 检查的预热/重试墙钟预算，秒，`>=0`；始终查询真实图像时刻。 |

## 5. extrinsics.yaml：安装外参

### 5.1 方向和单位

`T_A_B` 表示把 B 坐标中的点变换到 A：`p_A = R_A_B × p_B + t_A_B`。`parent_frame=A`、`child_frame=B`；平移是 child 原点在 parent 中的位置，单位米。RPY 单位弧度，使用 `R = Rz(yaw) × Ry(pitch) × Rx(roll)`。

因此，虽然分组叫 `camera_to_lidar`，其保存矩阵是 `T_camera_lidar`，作用方向为 **LiDAR 点 → Camera 点**；`lidar_to_imu` 保存 `T_lidar_imu`，作用方向为 **IMU 点 → LiDAR 点**。不要根据分组英文名自行取反。

### 5.2 Camera–LiDAR

| 参数 | 文件值 | 含义 |
|---|---|---|
| `extrinsics.camera_to_lidar.parent_frame` | `camera_link` | 外参父 frame，必须等于 `sensors.yaml/frames.camera`。 |
| `extrinsics.camera_to_lidar.child_frame` | `livox_frame` | 外参子 frame，必须等于 `sensors.yaml/frames.lidar`。 |
| `extrinsics.camera_to_lidar.translation.x` | `-0.02539429` | LiDAR 原点在相机机身坐标系中的 x 分量，m。 |
| `extrinsics.camera_to_lidar.translation.y` | `0.07684770` | LiDAR 原点在相机机身坐标系中的 y 分量，m。 |
| `extrinsics.camera_to_lidar.translation.z` | `0.07283270` | LiDAR 原点在相机机身坐标系中的 z 分量，m。 |
| `extrinsics.camera_to_lidar.rotation_rpy.roll` | `0.00861617` | `T_camera_lidar` 的 roll，rad。 |
| `extrinsics.camera_to_lidar.rotation_rpy.pitch` | `-0.02941703` | `T_camera_lidar` 的 pitch，rad。 |
| `extrinsics.camera_to_lidar.rotation_rpy.yaw` | `-0.02372037` | `T_camera_lidar` 的 yaw，rad。 |

### 5.3 LiDAR–IMU

| 参数 | 文件值 | 含义 |
|---|---|---|
| `extrinsics.lidar_to_imu.parent_frame` | `livox_frame` | 外参父 frame，必须等于 `sensors.yaml/frames.lidar`。 |
| `extrinsics.lidar_to_imu.child_frame` | `imu_link` | 外参子 frame，必须等于 `sensors.yaml/frames.imu`。 |
| `extrinsics.lidar_to_imu.translation.x` | `0.011` | IMU 原点在 LiDAR 坐标系中的 x 分量，m。 |
| `extrinsics.lidar_to_imu.translation.y` | `0.02329` | IMU 原点在 LiDAR 坐标系中的 y 分量，m。 |
| `extrinsics.lidar_to_imu.translation.z` | `-0.04412` | IMU 原点在 LiDAR 坐标系中的 z 分量，m。 |
| `extrinsics.lidar_to_imu.rotation_rpy.roll` | `0.0` | `T_lidar_imu` 的 roll，rad。 |
| `extrinsics.lidar_to_imu.rotation_rpy.pitch` | `0.0` | `T_lidar_imu` 的 pitch，rad。 |
| `extrinsics.lidar_to_imu.rotation_rpy.yaw` | `0.0` | `T_lidar_imu` 的 yaw，rad。 |

### 5.4 标定状态 validation

| 参数 | 文件值 | 含义 |
|---|---|---|
| `validation.calibration_frame_convention_confirmed` | `false` | 是否已核实原标定的机身/光学 frame、矩阵方向及单位。`false` 时启动器报警但保留数值；改为 `true` 只是状态声明，不会自动验证或修正外参。 |
| `validation.source` | 用户给定及本地标定情况说明 | 标定来源/依据的文字记录，随配置快照保存；不参与矩阵计算。当前记录还注明旧 bag 使用过临时 `z=0.08`。 |

启动器自动派生 FAST-LIO 所需 `T_imu_lidar=inverse(T_lidar_imu)`；FAST-LIO 的相机挂接为 `T_body_camera=inverse(T_lidar_imu) × inverse(T_camera_lidar)`。LIO-SAM 相机挂接为 `T_lidar_camera=inverse(T_camera_lidar)`。完整求逆的平移为 `-Rᵀt`，不是简单逐项取负。标定核实步骤见 [calibration.md](../docs/calibration.md)。

## 6. fastlio.yaml：FAST-LIO 定位

### 6.1 路径和接口

| 参数 | 文件值 | 含义与约束 |
|---|---|---|
| `source` | `$(work)/FAST_LIO_WS/src/FAST_LIO/config/mid360s.yaml` | 最先读取的已验证算法 YAML；本包加载后在运行时覆盖，不改原文件。LiDAR 类型、扫描线、噪声和原生时间同步等参数在此原配置中。 |
| `package_path` | `$(work)/FAST_LIO_WS/src/FAST_LIO` | 后端源码 ROS 包目录；用于发现包及校验本地源码实际读取的参数名。 |
| `prefix_path` | `$(work)/FAST_LIO_WS/devel` | 已编译工作空间前缀，供启动器发现节点与动态库；迁移到安装空间时填写实际前缀。 |
| `interface.odom_frame` | `camera_init` | FAST-LIO 世界坐标系，本地源码固定，配置要求保持此值。 |
| `interface.pose_frame` | `body` | 本地 FAST-LIO 位姿对应 IMU 原点/坐标轴，源码固定。 |
| `interface.odometry_topic` | `/Odometry` | 后端里程计输出话题，诊断使用；RTAB-Map 位姿主要通过历史 TF 查询。 |
| `interface.path_topic` | `/path` | 定位轨迹输出话题，供 RViz 显示。 |
| `interface.map_topic` | `/cloud_registered` | 世界系连续扫描输出，RViz 累积显示。本地该版本并非在此持续发布完整全局地图。 |
| `interface.scan_topic` | `/cloud_registered_body` | 已去畸变、位于 IMU/body 系的扫描点云；开启 LiDAR 辅助融合时由同步器取用。 |

`interface` 描述本地后端已有输出。改话题字段不会自动把第三方节点的发布端改名，须与实际输出或外部 remap 一致。

### 6.2 参数覆盖 parameters

| 参数 | 文件值 | 含义、单位与影响 |
|---|---|---|
| `parameters.feature_extract_enable` | `false` | 是否启用后端点云特征提取；当前沿用已验证的关闭方式。 |
| `parameters.point_filter_num` | `3` | 点数抽样间隔 N，通常每 N 点保留一个，应为正整数；增大可减少计算量和定位输入密度。 |
| `parameters.max_iteration` | `3` | 迭代滤波更新的最大迭代次数；增大可能提高收敛机会，也增加计算量。 |
| `parameters.filter_size_surf` | `0.5` | 定位输入面点体素边长，m；越大点越少。它不等于 RGB-D 重建体素。 |
| `parameters.filter_size_map` | `0.5` | 定位地图体素边长，m；影响后端地图密度和匹配资源。 |
| `parameters.cube_side_length` | `1000.0` | 局部地图维护立方体的边长，m；不是相机测距上限或导出范围。 |
| `parameters.runtime_pos_log_enable` | `false` | 控制后端运行状态/位置相关日志；本地源码仍可能打开 `Log/*.txt`，关闭此项不保证所有第三方文件写入都停止。 |
| `parameters.pcd_save.pcd_save_en` | `false` | 第三方自动 PCD 保存开关。本集成要求 `false`，改为 `true` 会被拒绝；使用 `export_cloud.py` 导出。 |

当前集成还要求原配置的 `preprocess.lidar_type=1`、`mapping.extrinsic_est_en=false`。原始 LiDAR/IMU 输入和外参最终由本包统一派生。

## 7. liosam.yaml：LIO-SAM 定位

| 参数 | 文件值 | 含义与约束 |
|---|---|---|
| `source` | `$(work)/LIO_SAM_WS/src/LIO-SAM-MID360/config/paramsLivoxIMU.yaml` | 先读取的本地 Livox 六轴 IMU 算法配置；噪声、重力、特征和滤波等基础值沿用该文件。 |
| `package_path` | `$(work)/LIO_SAM_WS/src/LIO-SAM-MID360` | 后端源码包目录，用于包发现和参数名校验。 |
| `prefix_path` | `$(work)/LIO_SAM_WS/devel` | 已编译后端前缀，用于可执行文件和动态库发现。 |
| `interface.odom_frame` | `odom` | LIO-SAM 里程计世界系；用于派生后端和 RTAB-Map 的坐标系参数。 |
| `interface.raw_map_frame` | `lio_map` | 后端自身 map frame，用于隔离它发布的单位 map→odom 变换；最终全局 `map` 由本包/RTAB-Map 管理。 |
| `interface.odometry_topic` | `/odometry/imu` | 高频融合里程计输出。虽然消息 child 名有 `odom_imu`，本地源码的 pose 已变换到 LiDAR，不能再当作 IMU 位姿重复转换。 |
| `interface.path_topic` | `/lio_sam/mapping/path` | 后端建图轨迹输出，供 RViz 使用。 |
| `interface.map_topic` | `/lio_sam/mapping/map_global` | 后端全局点云地图输出，供 RViz 使用。 |
| `interface.scan_topic` | `/lio_sam/deskew/cloud_deskewed` | 去畸变扫描输出，供可选 LiDAR 辅助融合使用。 |
| `parameters.lio_sam.savePCD` | `false` | 后端自动 PCD 保存。本集成要求 `false`，避免调用原保存逻辑；改为 `true` 会被拒绝。 |
| `parameters.lio_sam.loopClosureEnableFlag` | `false` | 公共配置中的后端回环初值，最终被 `system.yaml/localization.liosam_loop_closure` 覆盖。 |

此处 `interface` 的输出话题同样需匹配实际发布端。当前集成要求原配置 `lio_sam.sensor=livox`、`lio_sam.imuType=0`；六轴 IMU 的加速度单位处理沿用本地后端，不在输入端重复乘重力常数。

## 8. rtabmap.yaml：同步、建图、显示与导出

本文件分成五组：`topics` 用于 ROS remap；`ros` 是建图节点 ROS 参数；`core` 是 RTAB-Map 核心参数；`online` 控制在线地图；`export` 只供离线导出。ROS/online 参数保留布尔、整数和浮点类型，核心参数通过校验后转成 RTAB-Map 要求的字符串形式。

### 8.1 同步输出 topics

| 参数 | 文件值 | 含义与约束 |
|---|---|---|
| `topics.rgbd_image` | `/korey_3dgs/rgbd` | 本包同步器发布的 `rtabmap_msgs/RGBDImage`，建图节点和 GUI 共用；不要填写原始 `sensor_msgs/Image` 话题。 |
| `topics.scan_cloud` | `/korey_3dgs/scan_at_rgb` | 对齐到 RGB 时刻的 `sensor_msgs/PointCloud2`，在开启 LiDAR 辅助融合时发布并订阅。 |

两个输出必须是合法、互不相同的绝对 ROS 话题，且不能与原始/补偿传感器输入或后端扫描输出冲突。

### 8.2 ROS 节点与输入同步 ros

| 参数 | 文件值 | 含义、单位及最终行为 |
|---|---|---|
| `ros.subscribe_depth` | `false` | RTAB-Map 是否直接订阅独立 RGB/Depth/CameraInfo 深度链路；本包固定为 `false`，由输入同步器先组合。 |
| `ros.subscribe_rgb` | `false` | 是否直接订阅 RGB 图像链路；本包最终固定为 `false`。 |
| `ros.subscribe_stereo` | `false` | 是否使用双目输入；当前系统为 RGB-D，应保持 `false`。 |
| `ros.subscribe_rgbd` | `true` | 是否订阅组合的 RGBDImage；本包最终固定为 `true`。 |
| `ros.subscribe_odom_info` | `false` | 是否另订阅 RTAB-Map OdometryInfo；当前外部定位/TF 链路不提供该输入，应保持 `false`。 |
| `ros.approx_sync` | `true` | 本包原始输入同步是否采用近似时间同步；`false` 要求输入时间戳完全一致。开启扫描融合后，RTAB-Map 对组合后的输出另强制精确同步。 |
| `ros.approx_sync_max_interval` | `0.05` | 近似同步允许的最大时间间隔，秒，要求 `>=0.000001`。输入同步器使用此值匹配 RGB/Depth/Info；开启融合时也包括后端扫描。 |
| `ros.topic_queue_size` | `30` | 每个输入订阅队列容量，正整数，单位条消息；用于本包同步器，也传给 RTAB-Map。 |
| `ros.sync_queue_size` | `60` | 同步匹配缓存队列容量，正整数；较大可容忍到达顺序差异，但增加内存和潜在延迟。 |
| `ros.wait_for_transform` | `true` | RTAB-Map 是否等待所需 TF。它不控制诊断节点的 TF 等待预算。 |
| `ros.wait_for_transform_duration` | `0.3` | TF 等待秒数；本包扫描运动补偿也使用该值作为墙钟重试预算。历史图像需等定位 TF 到达后才能插值。 |
| `ros.odom_tf_linear_variance` | `0.001` | TF 里程计的平移方差，m²；TF 本身没有协方差，需设置与定位质量相符的常量。不是平移标准差。 |
| `ros.odom_tf_angular_variance` | `0.001` | TF 里程计的旋转方差，rad²；不是角度标准差。 |

较宽同步窗口不会自动修正传感器时钟；较长 TF 等待也无法修复缺失、错误或时间域不一致的 TF。

### 8.3 核心 core：关键帧、回环和配准

| 参数 | 文件值 | 含义、单位与影响 |
|---|---|---|
| `core.Rtabmap/DetectionRate` | `5.0` | 图像处理/回环检测频率上限，Hz；不是传感器采集帧率。场景文件会覆盖，`0` 表示不按此频率限流。 |
| `core.Rtabmap/LoopThr` | `0.11` | 视觉回环接受阈值，越高越严格；系统回环总开关关闭时强制为 `1.0`。 |
| `core.RGBD/Enabled` | `true` | 开启具有米制位姿/深度信息的 SLAM。本项目依赖该链路，应保持 `true`。 |
| `core.RGBD/LinearUpdate` | `0.01` | 更新地图的最小线位移门限，m；影响关键帧密度，与角位移和检测频率共同作用。场景文件会覆盖。 |
| `core.RGBD/AngularUpdate` | `0.02` | 更新地图的最小角位移门限，rad；场景文件会覆盖。 |
| `core.RGBD/NeighborLinkRefining` | `false` | 是否配准细化相邻节点约束；最终由系统 `enable_neighbor_refining` 决定。 |
| `core.RGBD/ProximityBySpace` | `false` | 在空间接近的工作记忆节点中检测近邻约束；启用时系统回环总开关也必须开启。 |
| `core.RGBD/ProximityByTime` | `false` | 在短时记忆节点中执行近邻检测；启用时系统回环总开关也必须开启。 |
| `core.RGBD/OptimizeFromGraphEnd` | `false` | `false` 从当前图最老节点一侧固定优化参考；`true` 从最新节点一侧固定，影响优化后参考系行为。 |
| `core.Reg/Force3DoF` | `false` | 是否限制为 x/y/yaw 三自由度；本项目要求完整六自由度，必须为 `false`。 |
| `core.Reg/Strategy` | `0` | 约束配准策略：`0` 视觉、`1` ICP、`2` 视觉+ICP。选择 `1/2` 时必须启用 `use_lidar_cloud`。它不替代 FAST-LIO/LIO-SAM 里程计。 |
| `core.Kp/MaxFeatures` | `500` | 图像最大特征数量，整数；`0` 不限，负数关闭提取。影响视觉描述与回环计算。 |
| `core.Optimizer/Strategy` | `1` | 位姿图优化器：`0` TORO、`1` g2o、`2` GTSAM、`3` Ceres；必须有相应编译依赖。 |
| `core.Optimizer/Iterations` | `20` | 位姿图优化迭代次数；系统图优化关闭时强制为 `0`。 |

### 8.4 核心 core：图像和数据库

| 参数 | 文件值 | 含义与影响 |
|---|---|---|
| `core.Mem/ImagePreDecimation` | `1` | 特征检测前 RGB 图像降采样倍率，正整数；必要时连带深度降采样。`1` 保留原分辨率，增大降低计算量。场景文件会覆盖。 |
| `core.Mem/ImagePostDecimation` | `1` | 图像存数据库前的降采样倍率，正整数；从原图计算，必要时连带深度降采样。增大后不能从数据库恢复原图细节。场景文件会覆盖。 |
| `core.Mem/SaveDepth16Format` | `false` | 是否将深度转为 16 位保存以减少内存；`false` 避免主动把浮点深度量化成 16 位。它不控制离线导出的 PNG 位深。 |
| `core.Mem/DepthCompressionFormat` | `.png` | 深度压缩格式。该版本 16 位可选 `.png/.rvl`，32 位浮点深度使用 `.png`。 |
| `core.Mem/BinDataKept` | `true` | 数据库是否保存图像/深度等二进制数据；后续稠密点云和图像导出需要这些数据。 |
| `core.Mem/NotLinkedNodesKept` | `true` | 是否在数据库保留未链接、被合并或删除的节点记录，便于后续检查/恢复。 |
| `core.Mem/RehearsalSimilarity` | `1.0` | 相似节点合并门限；当前取 `1.0` 以禁止常规相似图像合并，避免吞掉外部定位关键帧。 |
| `core.Mem/STMSize` | `30` | 短时记忆容量，整数，单位节点数；影响节点转入工作记忆和近邻检测范围。 |

### 8.5 核心 core：在线局部地图和 ICP

| 参数 | 文件值 | 含义、单位与影响 |
|---|---|---|
| `core.Grid/Sensor` | `1` | 局部地图来源：`0` 扫描、`1` 深度、`2` 两者。本包最终根据 `use_lidar_cloud` 强制选 `1` 或 `2`。 |
| `core.Grid/3D` | `true` | 保留三维局部地图；`false` 采用二维投影，不适合本项目完整三维表面重建目标。 |
| `core.Grid/DepthDecimation` | `1` | 深度生成局部点云前的降采样倍率，正整数。`2` 约每两个像素采样，`4` 更稀疏；场景文件会覆盖。 |
| `core.Grid/RangeMin` | `0.3` | 在线局部点云最小有效距离，m；近于该范围的点过滤。 |
| `core.Grid/RangeMax` | `3.0` | 在线局部点云最大有效距离，m；`0` 表示不设上限，仍受相机实际能力限制。 |
| `core.Grid/CellSize` | `0.005` | 在线局部地图分辨率/体素边长，m；场景文件会覆盖。减小增加点数和资源消耗，不等于提高测量精度。 |
| `core.Grid/NormalsSegmentation` | `false` | 是否用点法向区分地面和障碍；关闭后走快速高度过滤路径。 |
| `core.Grid/MinClusterSize` | `0` | 法向分割路径中允许投影的最小点簇数量，单位点；当前 `0` 不设正的最小簇门限，且法向分割已关闭。 |
| `core.Grid/MaxObstacleHeight` | `0.0` | 障碍点最大高度，m；`0` 关闭此高度上限。 |
| `core.Grid/MaxGroundHeight` | `0.0` | 地面分类的最大高度，m；`0` 关闭此阈值。关闭法向分割时，非零高度阈值会影响地面/障碍分类。 |
| `core.Grid/NoiseFilteringRadius` | `0.0` | 局部点云分割后的半径去噪搜索半径，m；`0` 关闭半径去噪。 |
| `core.Grid/NoiseFilteringMinNeighbors` | `5` | 半径去噪要求的最少邻居数量；仅在去噪半径非零时有实际作用。 |
| `core.Icp/VoxelSize` | `0.02` | ICP 配准前点云体素边长，m；`0` 关闭该采样，主要在 `Reg/Strategy=1/2` 时使用。 |
| `core.Icp/MaxCorrespondenceDistance` | `0.1` | ICP 点对应的最大距离，m；过大会接纳远距离错误匹配，过小可能找不到足够匹配。 |
| `core.Icp/Iterations` | `30` | ICP 最大迭代次数，整数；不是位姿图优化迭代次数。 |

### 8.6 在线地图 online

以下参数控制 MapsManager 拼接和发布地图，常用输出为 `/rtabmap/cloud_map`；[同版本 MapsManager 源码](https://raw.githubusercontent.com/introlab/rtabmap_ros/0.21.13-noetic/rtabmap_util/src/MapsManager.cpp)可核对其读取和生效位置。

| 参数 | 文件值 | 含义、单位与影响 |
|---|---|---|
| `online.cloud_output_voxelized` | `true` | 是否对拼接输出点云体素化，尺寸使用 `Grid/CellSize`。 |
| `online.cloud_subtract_filtering` | `false` | 拼接时过滤与已累计点云重叠的新增点，减少重复。 |
| `online.cloud_subtract_filtering_min_neighbors` | `2` | 上述重叠过滤的邻居门限；仅在其开启时使用。 |
| `online.map_filter_radius` | `0.0` | 按位姿距离筛选参与地图的节点，m；`0` 保留全部。 |
| `online.map_filter_angle` | `30.0` | 配合半径筛选的姿态门限，度；半径为零时不参与筛选。 |
| `online.map_always_update` | `true` | 是否把当前临时节点也加入地图更新。 |
| `online.latch` | `true` | 保留最后发布的地图消息供新订阅者接收。 |

### 8.7 离线导出 export

这些值只由 `export_cloud.py` 转成 `rtabmap-export` 选项，不传给建图节点。含义可对照[同版本导出工具源码](https://raw.githubusercontent.com/introlab/rtabmap/0.21.13-noetic/tools/Export/main.cpp)。导出脚本未指定 `--config-file` 时，优先使用数据库旁最新 session 快照中的导出配置；要明确使用当前修改后的 YAML，传入 `--config-file`。

| 参数 | 文件值 | 含义、单位与范围 |
|---|---|---|
| `export.min_range` | `0.3` | 离线点云最小深度距离，m，非负。 |
| `export.max_range` | `3.0` | 离线点云最大深度距离，m，非负；`0` 不设上限。 |
| `export.decimation` | `1` | 深度转点云前的采样倍率，正整数；`1` 保留数据库图像分辨率，场景文件会覆盖。 |
| `export.voxel` | `0.002` | 离线点云体素边长，m，非负；`0` 关闭体素采样，场景文件会覆盖。 |
| `export.noise_radius` | `0.0` | 离线半径去噪搜索半径，m，非负；`0` 关闭。 |
| `export.noise_k` | `5` | 半径内最少邻居数，本包要求正整数；去噪半径非零时使用。 |
| `export.optimization` | `2` | `0` 全局重新优化，`1` 迭代全局重新优化，`2` 优先使用数据库已存优化位姿（缺失时工具会回退重新优化），`3` 直接使用原始里程计位姿。 |
| `export.images` | `true` | 是否导出数据库关键帧 RGB、深度和内参，并生成对应帧清单。关闭不等于停止建图时保存图像。 |

脚本另导出一套原始里程计相机轨迹，该轨迹固定使用 `--opt 3`。`images` 对应数据库关键帧，不是完整原始视频流；官方导出会重新编码 RGB JPEG，深度 PNG 为 uint16 毫米。若需无损原始 RGB 和浮点深度，保留原 bag 与 `.rgbd_times.csv`，导出时使用 `--source-bag`。

## 9. 三种场景配置：逐项对比

`small_object.yaml`、`large_object.yaml`、`indoor_scene.yaml` 都只有下面 9 个参数。表格每一行覆盖三个文件中的同名参数，含义相同，取值不同。通过 `system.yaml/reconstruction.profile` 选择其中一个文件后，表内值覆盖 `rtabmap.yaml` 的对应项。

| 完整参数路径 | small_object.yaml | large_object.yaml | indoor_scene.yaml | 含义与调节影响 |
|---|---|---|---|---|
| `rtabmap.core.Rtabmap/DetectionRate` | `5.0` | `5.0` | `3.0` | 处理频率上限，Hz；室内降低以控制计算和数据库增长。 |
| `rtabmap.core.RGBD/LinearUpdate` | `0.01` | `0.05` | `0.10` | 最小地图更新线位移，m；小物体 1 cm、大物体 5 cm、室内 10 cm。减小通常保留更密关键帧。 |
| `rtabmap.core.RGBD/AngularUpdate` | `0.02` | `0.03` | `0.05` | 最小地图更新角位移，rad，约为 1.15°、1.72°、2.86°。 |
| `rtabmap.core.Mem/ImagePreDecimation` | `1` | `1` | `1` | 特征提取前图像降采样倍率；三者均保留原分辨率。 |
| `rtabmap.core.Mem/ImagePostDecimation` | `1` | `1` | `1` | 图像存库前降采样倍率；三者均保留原分辨率。 |
| `rtabmap.core.Grid/DepthDecimation` | `1` | `2` | `4` | 在线局部点云深度采样倍率；场景越大采样越稀疏。 |
| `rtabmap.core.Grid/CellSize` | `0.005` | `0.01` | `0.03` | 在线地图体素，m；分别为 5 mm、1 cm、3 cm。 |
| `rtabmap.export.voxel` | `0.002` | `0.005` | `0.02` | 离线导出体素，m；分别为 2 mm、5 mm、2 cm。 |
| `rtabmap.export.decimation` | `1` | `1` | `1` | 离线深度采样倍率；三者均使用数据库保存的图像分辨率。 |

这些文件当前不覆盖定位后端的滤波参数，也没有改变 `Grid/RangeMin/RangeMax`，不自动开启回环/图优化。室内模式仍需按相机有效测距范围设置深度距离；选择室内不会自动把远距离测量变可靠。

在线 5 mm、离线 2 mm 表示采样间距，不代表相机具有对应的测量精度。离线更小体素无法恢复建图存库前已丢失的图像细节。

## 10. 常用修改示例

### 10.1 回放当前选择的 bag

在现有 `system.yaml` 中修改以下对应字段，保留其他分组和参数：

```yaml
system:
  input_mode: bag
  use_sim_time: true
playback:
  bag_path: /home/korey/my_work/FAST_LIO_WS/data/mapping_20261129_175957.bag
  rate: 0.5
  pause: false
database:
  path: ~/maps/korey_3DGS/mapping_20261129_175957.db
  overwrite: false
```

启动器要求 bag 包含 `sensors.yaml/topics` 配置的 RGB、配准深度、CameraInfo、CustomMsg 点云和 IMU，且消息类型正确、时间域一致。可先查看，再运行第 1.2 节的校验/启动命令：

```bash
rosbag info /home/korey/my_work/FAST_LIO_WS/data/mapping_20261129_175957.bag
```

若 bag 话题不同，修改 `sensors.yaml/topics`。只有 RGB、CameraInfo 和 Odometry 的 bag 不满足要求；仅含普通 PointCloud2 的 bag 也不能直接作为这两个本地 CustomMsg 后端的定位输入。

### 10.2 实时采集

在 `system.yaml` 中设置：

```yaml
system:
  input_mode: live
  use_sim_time: false
sensors:
  enable_camera: true
  enable_lidar: true
```

核对 `sensors.yaml` 的设备选择和 Livox JSON 网络配置，再启动统一 launch。

### 10.3 切换定位后端和室内场景

```yaml
localization:
  backend: liosam
  liosam_loop_closure: false
reconstruction:
  profile: indoor_scene
  enable_loop_closure: true
  enable_graph_optimization: true
  enable_neighbor_refining: false
  use_lidar_cloud: false
```

该示例使用 LIO-SAM 提供外部定位、RTAB-Map 执行回环与图优化。需要后端已经编译且 `liosam.yaml` 路径正确；输入模式和数据库路径仍在各自分组配置。

### 10.4 调整同步、在线体素和导出体素

在 `system.yaml` 使用最后覆盖，可避免被场景文件再次覆盖：

```yaml
overrides:
  rtabmap:
    ros:
      approx_sync_max_interval: 0.05
    core:
      Grid/RangeMin: 0.4
      Grid/RangeMax: 2.5
      Grid/CellSize: 0.01
    export:
      min_range: 0.4
      max_range: 2.5
      voxel: 0.005
      decimation: 1
      optimization: 3
```

这里在线与离线都保留 0.4–2.5 m 范围，在线 1 cm 体素，离线 5 mm 体素，并在导出时使用原始里程计位姿。

导出时明确使用当前 YAML，输出目录需尚未存在：

```bash
rosrun korey_3dgs export_cloud.py \
  --config-file /home/korey/my_work/ROS_SDK/catkin_ws/src/korey_3DGS/config/system.yaml \
  --database ~/maps/korey_3DGS/mapping_20261129_175957.db \
  --output ~/maps/korey_3DGS/mapping_20261129_175957_export \
  --format both
```

## 11. 核对最终有效配置

```bash
# 只校验并导出有效参数、launch 和 RViz 配置
rosrun korey_3dgs start_reconstruction.py --validate --dump /tmp/korey_effective

# 建图运行后检查消息、TF、频率和参数
rosrun korey_3dgs check_system.py
```

`/tmp/korey_effective/effective.yaml` 包含实际加载的 ROS 参数及序列化运行配置，`runtime.launch` 是生成的启动链路。`--validate` 不启动建图节点，但会检查 bag 和后端/RTAB-Map 依赖；校验失败应先处理对应错误。

参数服务器与配置相同，只能证明映射值已加载；实际核心消费值还应结合启动日志与数据库保存记录核对。

相关实现与补充说明：

- [configuration.py](../src/korey_3dgs/configuration.py)：合并、路径解析、参数校验和受约束参数派生。
- [schema.py](../src/korey_3dgs/schema.py)：允许的字段及数据类型。
- [runtime.py](../src/korey_3dgs/runtime.py)：节点启动条件、bag 预检、数据库保护。
- [rgbd_lidar_sync.py](../scripts/rgbd_lidar_sync.py)：真实 RGB-D 同步、扫描对齐及时间记录。
- [export_cloud.py](../scripts/export_cloud.py)：离线参数校验、配置快照选择与导出。
- [详细配置约束](../docs/configuration.md)、[架构](../docs/architecture.md)、[标定](../docs/calibration.md)、[排障](../docs/troubleshooting.md)。
