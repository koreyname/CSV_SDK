# korey_3DGS 配置说明

Author: korey · Created: 2026-11-30 · Version: 1.0.0  
Description: 配置优先级、参数类型、生效位置及运行约束。

## 覆盖与路径

算法默认 → 公共配置 → 模式配置 → system.yaml/overrides。FAST-LIO 和 LIO-SAM 默认直接读取本机 mid360s.yaml / paramsLivoxIMU.yaml；原文件不会被修改。LiDAR 类型、扫描线、噪声、重力、滤波、时间同步沿用本机参数。项目禁用第三方自动全量 PCD 保存：FAST-LIO 无界保存耗内存，LIO-SAM 保存函数含删除输出目录操作；统一使用安全导出脚本。

`files` 可指定 sensors/extrinsics/fastlio/liosam/rtabmap 文件和 profiles 文件夹，支持绝对路径或相对于 system.yaml。文件未指定时使用包内默认值。`$(work)` 指当前包所属 my_work 根，便于本机独立工作空间定位。迁移/安装到其他目录时通过 YAML 填写实际 source/package_path/prefix_path，不依赖 ~/.bashrc 中存在另一种后端。

```yaml
overrides:
  rtabmap:
    core:
      Rtabmap/DetectionRate: 2.0
      Grid/RangeMin: 0.4
      Grid/RangeMax: 2.5
    export:
      voxel: 0.001
      decimation: 1
  sensors:
    camera:
      uvc_index: 0
```

支持的参数必须已在对应公共 YAML 中声明。添加核心参数可先在 rtabmap.yaml/core 增加，启动器使用安装版本 `rtabmap-export --params` 校验名称，并从安装的 Parameters.h 校验类型。公共配置、模式和用户覆盖均验证，后端 ROS 参数名还核对本地源码实际 nh.param 读取。布尔值必须是 YAML bool；不能写字符串 `"false"`。动态外参、帧、话题和回环等系统约束最后派生，冲突参数不允许绕过。

## 系统开关映射

| system.yaml 字段 | 实际行为 |
|---|---|
| `localization.backend` | 仅启动选择后端；两者本地均要求 CustomMsg=1 |
| `localization.liosam_loop_closure` | `/lio_sam/loopClosureEnableFlag` |
| `enable_loop_closure=false` | `Rtabmap/LoopThr=1.0`；禁止额外 Proximity 开关与此矛盾 |
| `enable_graph_optimization=false` | `Optimizer/Iterations=0` + 静态 map->定位世界 |
| `enable_neighbor_refining` | `RGBD/NeighborLinkRefining` |
| `use_lidar_cloud` | `subscribe_scan_cloud` + `Grid/Sensor=2`，从去畸变后端点云取数据 |
| `input_mode=bag` | 不启动驱动；预检后 `rosbag play --clock`，必须 use_sim_time=true |
| `visualization.*` | RViz/RTAB-Map GUI 启动与地图独立显示 |
| `database.overwrite=false` | 继续现有数据库；true 先重命名备份 |

回环阈值与优化迭代在 rtabmap.yaml 配置；总开关关闭时强制禁止。模式不会暗中开启回环。只开启回环而不开优化可用于记录约束；要观察全局修正请两者同时打开。LIO-SAM 自身回环建议保持关闭，以免与 RTAB-Map 的修正耦合。

## 四类 RTAB-Map 参数

`ros` 是 ROS 节点私有参数，保留 bool/int/double。`core` 是 RTAB-Map 核心参数，加载到同一私有命名空间时统一变为字符串。`online` 是 MapsManager 参数，控制在线地图点云/缓存/过滤。`export` 仅映射为离线工具的 CLI flags，绝不传给建图节点。

在线体素是 `Grid/CellSize`；局部降采样是 `Grid/DepthDecimation`；局部滤波是 `Grid/NoiseFiltering*`，地图关键帧筛选是 `map_filter_radius/angle`，输出是否体素化是 `cloud_output_voxelized`。此版没有 `cloud_output_voxel_size`，不能编造一个参数代替 Grid 配置。

离线使用 `--min_range/--max_range/--decimation/--voxel/--noise_radius/--noise_k`。`optimization=2` 使用数据库已保存优化位姿，官方工具在缺少保存位姿时会回退到重新优化；`3` 明确使用外部原始里程计；`0/1` 重新优化。对基准实验如需禁止离线重优化可显式设置为 3。

## 相机与时间

相机输入话题在 `sensors.yaml/topics` 配置：

```yaml
topics:
  rgb: /camera/rgb/image_rect_color
  depth: /camera/depth_registered/hw_registered/image_rect_raw
  camera_info: /camera/rgb/camera_info
```

同步节点读取这三项，生成 RTAB-Map 实际订阅的 RGBDImage。其输出话题配置在 `rtabmap.yaml/topics`，不会作为算法参数直接传入：

```yaml
topics:
  rgbd_image: /korey_3dgs/rgbd
  scan_cloud: /korey_3dgs/scan_at_rgb
```

发布端、RTAB-Map 和 RTAB-Map GUI 从这同一配置派生 Publisher/remap；scan_cloud 只在开启 LiDAR 辅助融合时使用。也可在 `system.yaml/overrides/rtabmap/topics` 覆盖，修改后重新启动统一 launch。不要把 Image 原始输入话题填到 RGBDImage 输出项，两者消息类型不同。

RGB width/height/fps 传给本地独立 UVC camera_node；Depth width/height/fps 查找 Astra.cfg 对应模式编号，IR 直接配置 `ir_mode=69`。模式在驱动枚举存在不等于硬件支持，启动后应检查实际 CameraInfo 和频率。`device_id` 选择 OpenNI 深度设备，UVC 用独立 `uvc_index`。相机命名空间修改时，topics/frames/extrinsics 必须同步改名，启动器会校验。

实时相机 RGB、配准深度和 CameraInfo 输出随 topics 配置重映射；选择驱动原生 depth_registered/image_raw 时直接订阅该输出，不把矫正深度重映射过去制造双发布者。注意本地device.launch.xml把驱动的浮点depth/image重映射到这个image_raw名称，它是32FC1米制输出；16UC1毫米输出位于depth/image_raw。开启硬件配准时二者均来自配准后的流，话题名不能代替实际配准/编码检查。关闭 enable_camera 表示由外部相机负责数据及内部 TF，本包不会再次发布该相机的内部 TF。

RGB-D 同步由本包输入节点执行，使用 ros.approx_sync、approx_sync_max_interval（本集成要求正秒数）、topic_queue_size、sync_queue_size；RTAB-Map 只订阅其组合 RGBDImage。开启扫描融合后本包先做运动补偿，RTAB-Map 的组合包/扫描使用精确同步。

时间补偿默认全零。非零时独立 relay 仅调整 header；CustomMsg 同时调整 timebase，保留逐点 offset_time。RGB 内参使用相同 RGB 偏移。驱动自己的颜色/深度/IR 偏移明确设零，避免应用两次。FAST-LIO 原生 LiDAR-IMU 时间同步仍沿用已有 YAML，不随意调整；若与 relay 同时做相同补偿会重复，必须依据标定选择唯一补偿来源。

bag 已有补偿且配置了新补偿时，`timestamps_already_compensated=true` 会拒绝启动。传输延迟不等于曝光偏差，不可把 rostopic delay 直接当作 time_offsets。

使用 `start_reconstruction.py --validate --dump /tmp/korey_effective` 可审查真正的参数、launch 图和 RViz 配置。运行中 check_system 对比参数服务器；实际核心消费值需结合节点启动日志及保存数据库的参数检查，参数服务器相同不单独证明算法已消费。
