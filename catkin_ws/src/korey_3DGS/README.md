<div align="center">
  <img src="assets/korey-3dgs.svg" alt="korey · 3DGS：立体 K、点云与高斯椭圆" width="176" height="176">
  <h1>korey_3DGS</h1>
  <p><strong>多传感器融合定位 · 彩色稠密三维重建</strong></p>
  <p>Offline Multi-Sensor 3D Reconstruction</p>
  <p>FAST-LIO2 / LIO-SAM · RTAB-Map · PyQt5 + RViz</p>
  <p><a href="packages/korey-3dgs_1.0.0_amd64.deb">下载 v1.0.0 安装包</a> · <a href="#安装与启动">安装与启动</a> · <a href="#开始一次重建">开始重建</a> · <a href="#配置步骤">配置步骤</a></p>
</div>

---

korey_3DGS 是面向 **ROS Bag 离线数据**的桌面三维重建软件。通过 LiDAR 与 IMU 完成定位，结合 RGB、配准深度和相机内参生成彩色稠密点云，可保存数据库、导出地图与轨迹，并在内嵌 RViz 中查看重建过程和最终结果。

| 项目 | 说明 |
| --- | --- |
| 当前版本 | **1.0.0** · 作者：korey |
| 运行平台 | **Ubuntu 20.04 · amd64 / x86_64 · ROS Noetic** |
| 定位后端 | FAST-LIO2、LIO-SAM，可在界面中切换 |
| 数据组合 | Livox MID360S LiDAR / IMU + Astra Pro Plus RGB-D |
| 重建场景 | 小物体、大物体、室内环境 |
| 发布包目录 | [`packages/`](packages/) |

当前版本提供离线重建和后续 3DGS 所需的数据导出接口；桌面界面不提供设备采集、录包或高斯训练功能。

## 安装与启动

### 1. 准备运行环境

使用 Ubuntu 20.04 的 amd64 桌面环境，确保图形会话与 OpenGL 可用。安装依赖需要网络，以及可用的 Ubuntu `main` / `universe` 和 ROS Noetic 软件源。

安装包包含本软件、本地适配的定位后端和 Livox 消息支持；ROS、Qt、RTAB-Map 等公共依赖由 APT 解析安装，无需另建 Catkin 工作空间。

### 2. 安装 DEB

在本 README 所在目录打开终端，执行：

```bash
sudo apt update
sudo apt install ./packages/korey-3dgs_1.0.0_amd64.deb
```

如果单独下载了安装包，在下载目录执行 `sudo apt install ./korey-3dgs_1.0.0_amd64.deb`。使用 APT 安装可同时处理依赖；本 DEB 本身不包含完整离线依赖集合。

可查看安装包的 SHA256 摘要，用于文件传输前后的完整性比对；同版本重新打包后摘要也会变化：

```bash
sha256sum packages/korey-3dgs_1.0.0_amd64.deb
```

### 3. 启动软件

在应用菜单搜索 **korey_3DGS**，或在终端执行：

```bash
korey-3dgs
```

入口会自动加载运行环境，正常使用不需要手动 `source`，也不需要 `sudo`。

## 准备输入数据

选择包含以下五类数据的 `.bag` 文件。界面会在开始前检查消息、类型和时间域；话题名称不同，可在“高级配置”中修改映射。

| 数据 | 默认话题 | 消息类型 |
| --- | --- | --- |
| LiDAR 点云 | `/livox/lidar` | `livox_ros_driver2/CustomMsg` |
| IMU | `/livox/imu` | `sensor_msgs/Imu` |
| RGB 图像 | `/camera/rgb/image_rect_color` | `sensor_msgs/Image` |
| 已配准深度 | `/camera/depth_registered/hw_registered/image_rect_raw` | `sensor_msgs/Image` |
| RGB 相机内参 | `/camera/rgb/camera_info` | `sensor_msgs/CameraInfo` |

两个内置定位后端均使用 Livox **CustomMsg**；普通 `PointCloud2` 不能直接替代。只有 RGB、CameraInfo 或已有 Odometry，缺少原始 LiDAR、IMU、深度的 Bag 无法完成本软件的重建流程。

深度须与 RGB 对应到一致的投影几何。默认话题在已有数据中为 `32FC1` 米制深度；不能仅根据 `image_raw` 名称判断数据单位或是否配准。相机内参以 Bag 中的 CameraInfo 为准。

## 开始一次重建

1. **选择数据与输出**：浏览并选择 Bag，等待预检完成；选择可写的保存目录并填写任务名称，默认保存到 `~/maps/korey_3DGS`。每次任务创建独立的时间戳目录。
2. **选择输出格式**：默认“数据库 + PLY 彩色点云”，也可选择 PCD、PLY + PCD 或仅数据库；按需勾选关键帧 RGB / Depth / 内参、原始定位轨迹和相机轨迹。
3. **选择定位与场景**：选择 FAST-LIO2 或 LIO-SAM，再选择小物体、大物体或室内场景。
4. **确认重建开关**：默认开启 RTAB-Map 视觉回环、全局位姿图优化和相邻关键帧约束细化；LiDAR 点云参与局部地图构建默认关闭。
5. **设置离线回放**：默认倍率 `1.0`，起点 `0` 秒，持续时间 `0` 表示回放所选起点之后的全部数据。处理跟不上时可降低倍率。
6. **点击“开始建图”**：等待检查、初始化、回放、处理剩余消息、保存数据库、导出与验收完成。**回放进度达到 100% 后仍需等待任务结果。**
7. **查看结果**：完成后打开输出目录；存在有效 PLY 时，软件会自动载入最终地图。

运行中可点击“暂停”和“继续”。点击“停止”时，可以选择保存部分地图；部分结果与完整成功会分别标记。保存与导出期间请等待软件正常结束。

右侧视图支持左键旋转、中键平移、滚轮缩放；可通过显示菜单切换图层，调整点大小、透明度和颜色。LiDAR 地图是定位预览，RGB-D 地图是彩色稠密重建结果，两者可独立显示。

## 配置步骤

### 1. 先设置主界面选项

主界面的定位后端、重建场景、回放参数、重建开关和输出选项会应用到当前任务。高级配置中存在同类字段时，以主界面当前选择为准；桌面任务自动使用 Bag 模式、仿真时间和独立数据库路径。

| 选项 | 作用与默认值 |
| --- | --- |
| 定位后端 | FAST-LIO2 / LIO-SAM，默认 FAST-LIO2 |
| 视觉回环 | 检测重复到访的位置，默认开启 |
| 全局位姿图优化 | 利用图约束调整全局位姿，默认开启 |
| 相邻关键帧约束细化 | 细化相邻帧约束，默认开启，可能增加计算量 |
| LiDAR 点云参与局部地图构建 | 默认关闭；关闭后仍使用 LiDAR / IMU 定位 |
| LIO-SAM 自身回环 | 在高级配置中单独设置，默认关闭，与 RTAB-Map 回环分别控制 |

### 2. 按数据修改高级配置

点击窗口上方的 **“高级配置”**，在对应页签修改 YAML，点击“保存”后会校验配置。下面的示例用于修改对应页签的局部内容，请保留其他字段。

| 页签 | 配置内容 |
| --- | --- |
| `system` | 系统选项、配置引用和最终覆盖项 `overrides` |
| `sensors` | 输入话题、坐标帧、时间偏移和诊断阈值 |
| `extrinsics` | 相机—LiDAR、LiDAR—IMU 安装外参 |
| `fastlio` / `liosam` | 对应定位后端的参数 |
| `rtabmap` | RGB-D 同步、重建核心参数与导出参数 |
| `small_object` / `large_object` / `indoor_scene` | 三种场景的关键帧与采样配置 |

**输入话题**：Bag 中的话题名称不同，在 `sensors` 页签修改 `topics`，例如：

```yaml
topics:
  lidar: /livox/lidar
  imu: /livox/imu
  rgb: /camera/rgb/image_rect_color
  depth: /camera/depth_registered/hw_registered/image_rect_raw
  camera_info: /camera/rgb/camera_info
```

**时间偏移**：同一页签的 `time_offsets` 单位为秒，默认为 `0.0`。仅在已有时间标定依据时调整。离线相机内参来自 Bag，填写在线相机标定 URL 不会覆盖它。

**安装外参**：在 `extrinsics` 页签修改 `camera_to_lidar` 与 `lidar_to_imu`。`T_parent_child` 表示将 child 坐标系中的点转换到 parent 坐标系；平移单位为米，RPY 单位为弧度，旋转顺序为 `Rz(yaw) × Ry(pitch) × Rx(roll)`。默认数值对应已有安装，应按自己的标定结果确认方向、机身帧与光学帧。

### 3. 根据场景调整重建密度

以下为 v1.0.0 初始场景参数，界面中的摘要会反映实际配置和覆盖项：

| 场景 | 关键帧检测率 | 平移 / 旋转阈值 | 在线体素 | 导出体素 |
| --- | --- | --- | --- | --- |
| 小物体 `small_object` | 5 Hz | 0.01 m / 0.02 rad | 5 mm | 2 mm |
| 大物体 `large_object` | 5 Hz | 0.05 m / 0.03 rad | 10 mm | 5 mm |
| 室内 `indoor_scene` | 3 Hz | 0.10 m / 0.05 rad | 30 mm | 20 mm |

例如在 `small_object` 页签调整关键帧阈值与点云采样：

```yaml
rtabmap:
  core:
    Rtabmap/DetectionRate: 5.0
    RGBD/LinearUpdate: 0.01
    RGBD/AngularUpdate: 0.02
    Grid/CellSize: 0.005
  export:
    voxel: 0.002
    decimation: 1
```

较小的阈值和体素会增加数据量与计算开销。体素大小表示采样间距，不代表传感器测量精度。配置通常按“公共配置 → 场景配置 → `system.overrides`”合并；调整场景后未生效时，检查覆盖项。

### 4. 保存、备份与恢复配置

在高级配置窗口中：

- **保存**：校验后写入当前用户配置，供后续任务使用。
- **导出完整 YAML**：备份系统、传感器、外参、后端和场景配置。
- **导入 YAML**：导入系统 YAML 或完整桌面配置；迁移电脑后核对其中的本机路径。
- **恢复项目默认值**：载入安装包默认配置，确认后点击保存。

默认用户配置文件为 `~/.config/korey_3dgs/settings.yaml`。每个任务还会保存独立配置快照，修改用户设置不会改变已经生成的任务快照。

## 输出结果与保存位置

```text
~/maps/korey_3DGS/<任务名称>_<时间戳>/
├── reconstruction.db                    # RTAB-Map 数据库
├── reconstruction.db.session-*.yaml     # 实际运行配置快照
├── reconstruction.db.rgbd_times.csv     # RGB-D 同步时间记录
├── config/                             # 完整任务配置及 effective.yaml
├── logs/                               # 检查、定位、保存和导出日志
├── export/                             # 按输出选项生成
│   ├── map_cloud.ply                   # 彩色点云
│   ├── map.pcd                         # 可选 PCD
│   ├── map_camera_poses.txt             # 可选相机轨迹，遵循优化开关
│   ├── raw_camera_poses.txt             # 可选外部里程计相机轨迹
│   ├── map_rgb/                        # 可选关键帧 RGB
│   └── map_depth/                      # 可选关键帧深度
├── trajectory/raw_odometry.csv         # 可选后端原始定位轨迹
├── job.json                            # 任务参数
└── result.json                         # 任务结果与验收状态
```

选择“仅 RTAB-Map 数据库”时不执行额外导出；实际文件以所选输出选项为准。选择 PCD 时也保留原生 PLY，便于最终地图预览。

关键帧 RGB 导出为 JPEG，深度导出为 `uint16` 毫米 PNG。需要保留原始图像或浮点深度时，同时保管原始 Bag；归档数据库时保留同名 session 快照和 `rgbd_times.csv`。

| 路径 | 用途 |
| --- | --- |
| `/opt/korey_3dgs` | 软件与默认配置 |
| `~/.config/korey_3dgs/` | 用户配置 |
| `~/.local/share/korey_3dgs/desktop/` | 桌面 ROS Master 日志 |
| `~/maps/korey_3DGS/` | 默认结果目录，可在界面中更改 |

## 常见问题

| 现象 | 处理方法 |
| --- | --- |
| 安装提示依赖不可用 | 检查系统为 Ubuntu 20.04 amd64，并确认 Ubuntu 与 ROS Noetic 软件源可用后重新执行 `sudo apt update` |
| Bag 检查失败 | 根据界面提示核对五类数据、话题名称、CustomMsg 类型及消息时间域 |
| “开始建图”不可用 | 等待 Bag 检查和内嵌 RViz 初始化完成，查看运行日志中的错误 |
| RGB 正常但没有彩色地图 | 核对配准深度、CameraInfo、RGB-D 时间同步及外参 |
| TF 时间外推或处理落后 | 核对数据时间与定位覆盖范围，降低回放倍率后重新运行 |
| 进度 100% 后仍在运行 | 等待剩余消息处理、数据库保存和导出验收结束 |
| 地图无显示或点云不更新 | 检查图层开关、有效深度和关键帧数量；回放期间地图尚未生成时，视图可能为空 |
| 提示旧配置路径无效 | 先导出备份，再在高级配置中恢复安装包默认值并重新配置 |
| 任务失败或部分完成 | 查看 `result.json`、`logs/validation.log`、`logs/backend.log`、`logs/export.log` 和 `export/map_export.log` |

## 更新与卸载

后续版本的 `.deb` 统一放在 `packages/` 目录，按版本号区分，例如 `korey-3dgs_1.0.1_amd64.deb`。更新时对新文件执行与首次安装相同的 APT 命令即可：

```bash
# 将文件名替换为实际下载的新版本
sudo apt install ./packages/korey-3dgs_1.0.1_amd64.deb
```

更新前可通过“导出完整 YAML”备份配置。更新会保留用户配置和地图；配置版本不兼容时，软件保留旧文件并提示加载默认值。

卸载软件：

```bash
sudo apt remove korey-3dgs
```

卸载保留用户目录中的地图、标定、Bag 和日志。软件及第三方许可证安装在 `/usr/share/doc/korey-3dgs/copyright`，也可在软件“关于”窗口查看许可信息。
