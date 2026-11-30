# korey_3DGS 架构与设计

Author: korey · Created: 2026-11-30 · Version: 1.0.0  
Description: 本地接口、外部位姿时序、TF 所有权和模块职责。

目标是复用本地已运行的定位算法，以 LiDAR-IMU 位姿驱动 RGB-D 重建。禁止重新实现 SLAM、修改第三方核心或覆盖原配置。不实现 3DGS 训练；导出接口可用于后续训练和语义建图。

## 方案选择与职责

纯 XML 无法把 rosparam 中的字典可靠用于所有 include 条件和参数。新增 Odometry 转换节点又会引入 twist、协方差和重复外参问题。本项目选择 **Python 配置解析 + ROSLaunch API + 已有动态 TF + 静态外参组合**，符合用户指定的松耦合方案。

`configuration.py` 只负责读 YAML、校验和生成实际参数；`transforms.py` 负责 SE(3)；`runtime.py` 负责 launch 图、数据库互斥和 bag 预检。启动器生成临时 ROSLaunch，将有效 YAML 作为绝对 ROS 参数加载。模型参数和驱动配置分开，不把 system.yaml 当成节点私有参数直接灌入。

每个运行实例保存配置快照，所有包发现路径来自 backend YAML 中的 package_path/prefix_path。默认路径相对工作根解析，不需要手动 source 两种后端。现有 sensor_bringup 保持原样；集成版 sensors.launch 复用 Astra device/processing/frames include 和现有 Livox 可执行程序，暴露独立 RGB 尺寸及频率。

## 位姿物理定义

- FAST-LIO：`pointBodyToWorld` 首先应用 `offset_R_L_I/offset_T_L_I` 到 LiDAR 点，再应用 `state_point.rot/pos`。`publish_odometry` 把 `state_point` 发为 `camera_init/body`，因此 body 是 IMU。参数 `mapping/extrinsic_*` 为 `T_imu_lidar`。
- LIO-SAM：mapping 的 `/lio_sam/mapping/odometry` 和 incremental mapping 都是 LiDAR pose，尽管 child 字段固定为 `odom_mapping`。IMU 预积分内部状态在 IMU 原点，发布前 `imuPose.compose(imu2Lidar)`，因此 `/odometry/imu_incremental` 的 pose 是 LiDAR，即使 child 为 `odom_imu`；`/odometry/imu` 是 mapping 与高频增量融合后的 LiDAR pose。其 twist 混用原始实现约定，项目不转换/冒充正确相机 twist。
- LIO-SAM `imuConverter` 先用 R_lidar_imu 旋转 IMU 测量到 LiDAR 轴，再在 IMU 原点做预积分，所以内部平移构造只用 `extrinsicTrans`。默认本机内置 IMU 的旋转为单位阵。

LIO-SAM 配置 lidarFrame=baselinkFrame=livox_frame，避开上游在构造时查询最新静态 lidar2baselink。其 IMU 节点 `/tf` 隔离为 `/korey_3dgs/liosam_tf_raw`，仅透传带原始时间的 `odom -> livox_frame`，丢弃 `lio_map -> odom`。mapping 另发 `odom -> lidar_link`（硬编码名）作为独立叶节点，不连接回主传感器链，不重复应用外参。

## RTAB-Map 时序

安装版本 0.21.13 的 `odom_frame_id` 指定外部 TF；核心 `odomTFUpdate(stamp)` 按传感器数据 stamp 查询 `odom_frame_id -> frame_id`，不是 `Time(0)`。本包同步器先近似同步 RGB/Registered Depth/CameraInfo，记录实际三者时间，以真实 RGB stamp 发布 RGBDImage；CameraInfo 内参值不变，组合包参考时刻统一为 RGB。tf2 在相邻定位样本间插值。缺失或超出历史范围则拒绝该帧，不创建额外视觉/ICP 里程计。

默认 RTAB-Map 关闭邻边细化、空间/时间近邻回环、回环概率接受和全局优化。`Optimizer/Iterations=0` 时这个版本不发布 map TF，因此本包发布静态 `map -> odom_frame`；开启优化时关闭此静态边，只允许 RTAB-Map 发布。

可选 `use_lidar_cloud` 使用已去畸变的 `/cloud_registered_body` 或 `/lio_sam/deskew/cloud_deskewed`，不把原始 CustomMsg 转换成丢失逐点时间的定位输入。由于此版在订阅 scan 时以 scan stamp 为参考，本包先用 `lookup_transform_full(lidar,t_rgb,scan,t_scan,odom)` 将点云运动补偿到真实 RGB 时刻，再发布同 stamp 的 RGBDImage 和 PointCloud2，RTAB-Map 使用精确同步。原始 RGB/Depth/CameraInfo/scan 时间另存数据库旁 `.rgbd_times.csv`。因此开启辅助融合也不会用扫描时刻假冒曝光时刻。

运行快照通过 `/korey_3dgs/runtime` 的 YAML 字符串传递；不用字典嵌套 RTAB 核心键，因为 rosparam 会把 `RGBD/LinearUpdate` 里的斜杠解释为参数命名空间。真正节点参数仍分别按其正确绝对名称加载，诊断通过解析快照逐项比较。

## TF 所有权

| 边 | 发布者 |
|---|---|
| camera_init -> body | 原 FAST-LIO |
| odom -> livox_frame | 原 LIO-SAM，经本包筛选透传 |
| odom -> lidar_link | 原 LIO-SAM mapping |
| body -> camera / lidar -> camera、lidar -> imu | 本包 extrinsic_tf，唯一外参来源 |
| 相机机身 -> RGB/Depth -> optical | live 复用 Astra frames；bag 复用其已录相机内部静态 TF |
| map -> camera_init/odom | 基准本包静态单位变换；优化模式 RTAB-Map 动态修正，互斥 |

每个 child 只能有一个 parent。bag 内旧世界、旧定位、旧相机-雷达安装 TF 均不进入当前树；仅显式选择五类传感器话题交给 rosbag play。深度图必须配准到 RGB optical frame，机身安装外参不能当作光学外参。
