<div align="center">
  <img src="assets/korey-3dgs.svg" alt="korey_3DGS" width="144" height="144">
  <h1>korey_3DGS</h1>
  <p><strong>多传感器融合定位 · 彩色稠密三维重建</strong></p>
  <p><a href="./korey-3dgs_1.1.1_amd64.deb">下载 v1.1.1 安装包</a> · <a href="#安装与升级">安装与升级</a> · <a href="#运行软件">运行软件</a> · <a href="#参数修改">参数修改</a> · <a href="#版本更新记录">版本更新记录</a></p>
</div>

korey_3DGS 支持实时采集与 ROS Bag 离线重建，可选择 FAST-LIO2、LIO-SAM 或离线 FAST-LIO2 + STD 定位，结合 RGB-D 数据生成彩色稠密地图，并保存数据库、点云、关键帧与轨迹。

| 项目 | 说明 |
| --- | --- |
| 当前版本 | **1.1.1** |
| 发布日期 | 2026-12-02 |
| 适用系统 | Ubuntu 20.04 · amd64 / x86_64 · ROS Noetic |
| 输入方式 | Live 实时采集 / ROS Bag 离线回放 |
| 重建场景 | 小物体、大物体、室内环境 |
| 本版更新 | Korey3DGS Logo 启动动画、配置加载提示与初始化进度 |

## 发布文件

| 文件 | 用途 |
| --- | --- |
| [korey-3dgs_1.1.1_amd64.deb](./korey-3dgs_1.1.1_amd64.deb) | 安装或升级桌面软件 |
| [korey-3dgs_1.1.1_sources.tar.xz](./korey-3dgs_1.1.1_sources.tar.xz) | 本版本对应构建源码，包含算法修改、Ceres 源码及许可证；独立构建步骤见归档根目录 `SOURCE_BUILD.md` |
| [dependencies.json](./dependencies.json) | 本次构建的运行依赖及版本记录 |
| [SHA256SUMS](./SHA256SUMS) | 本版本安装包、源码归档、README 和图标的完整性校验 |

安装软件只需 DEB 与可用的软件源；需要复现构建时再下载对应源码归档。

## 安装与升级

使用具备图形桌面和 OpenGL 支持的 Ubuntu 20.04 amd64 系统。安装依赖需要网络，并需启用可用的 Ubuntu `main`、`universe` 和 ROS Noetic 软件源。

在安装包所在目录打开终端：

```bash
sudo apt update
sudo apt install ./korey-3dgs_1.1.1_amd64.deb
```

首次安装和旧版本升级使用相同命令。APT 会自动处理运行依赖；安装包不包含完整的离线依赖集合。可用以下命令核对本次发布文件的完整性：

```bash
sha256sum -c SHA256SUMS
```

安装后可核对版本，输出应为 `1.1.1`：

```bash
dpkg-query -W -f='${Version}\n' korey-3dgs
```

升级前，可在“高级配置”中使用“导出完整 YAML”备份设置。升级保留用户配置和已有地图，因此新版本的默认参数不会自动覆盖已保存的设置。需要采用新默认值时，先备份，再选择“恢复项目默认值”并保存，或按下方更新记录逐项调整。

### 从官方 Git 仓库更新

已克隆 `koreyname/CSV_SDK` 的用户，可以在仓库根目录执行：

```bash
cd "$HOME/my_work/ROS_SDK"
bash update
```

脚本拉取官方 `origin/main`，选取 `packcing/` 中已提交的本机架构最新 DEB，核对包信息和 SHA256，再通过 APT 安装；相同版本会重新安装。安装时按提示输入 sudo 密码。`bash update --check` 会拉取并校验发布文件，只显示版本，不安装软件。

当前须位于 `main` 分支，且工作区没有未提交修改或未跟踪文件。分支冲突、校验失败或已安装版本更高时会停止并提示。维护者需先将新版发布文件提交并推送到官方仓库，其他主机才能获取更新。

## 运行软件

在应用菜单搜索 **korey_3DGS**，或在终端运行：

```bash
korey-3dgs
```

软件自动加载运行环境，日常使用无需手动加载 ROS 环境，也无需使用 `sudo`。

### 启动与加载

1. 启动后显示 **Korey3DGS Logo 动画**，依次显示“配置加载 → ROS 环境 → 三维可视化”的实际初始化步骤。
2. 配置加载时显示读取的 YAML 文件与用户设置；ROS Master 和 RViz 初始化成功后，软件自动进入最大化的主界面。
3. 启动页百分比表示初始化步骤进度。进入主界面后，选择 Bag 或实时输入并等待输入检查通过，再开始建图。

启动中可以点击“取消”或按 `Esc`。软件会等待正在执行的加载步骤结束，再清理本次启动的进程。必要配置、ROS Master 或 RViz 初始化失败时，启动页会显示具体原因，点击“关闭”退出。

用户配置不可用时，软件会保留原文件、回退到项目默认配置，并在主界面“运行日志”中记录原因。ROS Master 日志位于 `~/.local/share/korey_3dgs/desktop/<进程号>/`；进入主界面后的单次任务日志另存于任务目录 `logs/`。

### 离线重建

1. 在“输入模式”选择 **Bag · 离线回放**，选择 `.bag` 文件并等待检查通过。
2. 设置输出目录和任务名称，选择定位后端、重建场景及输出格式。
3. 按需调整回放倍率、起点和时长；时长为 `0` 表示播放起点后的全部数据。
4. 点击“开始建图”。运行中可暂停或继续，也可停止并保存部分结果。
5. 回放达到 100% 后，等待剩余数据处理、数据库保存和地图导出完成，再查看任务结果。

### FAST-LIO2 + STD 离线重建

该后端仅支持 Bag，选择后软件会切换到离线回放模式。STD 回环检测和 STD / GTSAM 历史位姿优化分别由主界面开关控制。

- **开启“RGB-D 彩色稠密重建”**：先完成激光回环、历史轨迹优化与激光地图保存，再使用最终历史轨迹回放 RGB-D 数据，生成彩色地图。等待两个阶段全部完成后再查看最终结果。
- **关闭“RGB-D 彩色稠密重建”**：只要求 LiDAR 与 IMU 输入，保存原始、优化激光地图及完整轨迹，不生成 RGB-D 数据库和彩色地图。
- 选择 STD 后默认关闭 RTAB-Map 视觉回环、全局位姿图优化和相邻关键帧约束细化。需要时可手动启用；此时 RTAB-Map 的额外优化可能继续改变彩色地图轨迹。

### 实时重建

1. 在“输入模式”选择 **Live · 实时建图**。
2. 设备已运行时，选择“接入已运行的设备”，填写设备使用的 ROS Master 地址并检查输入。
3. 需要由软件启动设备时，选择“由 GUI 启动设备”；本机须已准备可用的 Astra、Livox 驱动，并在高级配置中设置相机与雷达连接参数。
4. 输入检查通过后，选择输出、定位后端和场景，点击“开始建图”。结束时点击“停止并保存”，等待保存与导出完成。

接入已有设备时，停止任务会保留外部设备运行。暂停、继续和回放倍率仅用于 Bag 模式。

Live 模式请使用 FAST-LIO2 或 LIO-SAM 定位后端。

### 输入数据要求

Live 和 Bag 的 RGB-D 彩色重建均需提供以下五类数据，话题名称可在“高级配置 → sensors → topics”中修改。FAST-LIO2 + STD 关闭 RGB-D 重建时只检查 LiDAR 与 IMU。

| 数据 | 默认话题 | 消息类型 |
| --- | --- | --- |
| LiDAR 点云 | `/livox/lidar` | `livox_ros_driver2/CustomMsg` |
| IMU | `/livox/imu` | `sensor_msgs/Imu` |
| RGB 图像 | `/camera/rgb/image_raw` | `sensor_msgs/Image` |
| 已配准深度 | `/camera/depth/image_raw` | `sensor_msgs/Image` |
| RGB 相机内参 | `/camera/rgb/camera_info` | `sensor_msgs/CameraInfo` |

深度须与 RGB 的投影几何对应，相机内参须匹配实际图像。普通 `PointCloud2` 不能直接替代上述 Livox `CustomMsg`；缺少所选重建模式需要的数据时，输入检查无法通过。

### 查看结果

默认结果位置为 `~/maps/korey_3DGS/<任务名称>_<时间戳>/`，可在主界面修改。每次任务使用独立目录。

RGB-D 重建的常用输出如下：

| 结果 | 位置 |
| --- | --- |
| 重建数据库 | `reconstruction.db` |
| 彩色点云 | `export/map_cloud.ply` |
| PCD 点云 | `export/map.pcd`，勾选 PCD 输出时生成 |
| 关键帧与相机轨迹 | `export/`，按所选输出选项生成 |
| 原始定位轨迹 | `trajectory/raw_odometry.csv`，勾选后生成 |
| 任务设置与运行日志 | `config/`、`logs/` |
| 任务结果 | `result.json` |

地图视图支持左键旋转、中键平移和滚轮缩放，可切换图层、点大小、透明度与颜色。任务完成后，有效的 PLY 地图会自动载入预览。归档数据库时请同时保留同名 `.session-*.yaml` 和 `.rgbd_times.csv` 文件。

FAST-LIO2 + STD 还会在任务目录保存：

| 结果 | 位置 |
| --- | --- |
| 原始 / 优化激光地图 | `std/map_raw.pcd`、`std/map_raw.ply`、`std/map_optimized.pcd`、`std/map_optimized.ply` |
| 原始 / 优化完整轨迹 | `std/trajectory_raw.tum`、`std/trajectory_optimized.tum` |
| 回环与同步记录 | `std/loops.csv`、`std/loop_residuals.csv`、`std/sync.csv`、`std/report.json` |
| 两阶段处理记录 | `std_pipeline_report.json` |

通过“显示图层”可分别查看 STD 原始 / 优化地图、轨迹、回环连线与匹配子地图。纯激光模式以 `std/` 输出为准；彩色重建模式同时生成上述 RGB-D 结果。

## 参数修改

### 常用选项

优先在主界面设置输入模式、定位后端、场景、输出格式、回放参数和重建开关。

下表默认值以 1.1.1 安装包随附配置为准；已有用户配置和手动选择的选项优先。

| 选项 | 说明 |
| --- | --- |
| 定位后端 | FAST-LIO2 / LIO-SAM / FAST-LIO2 + STD，默认 FAST-LIO2 |
| RGB-D 彩色稠密重建 | 默认开启；STD 后端可关闭，切换为纯激光输出 |
| RTAB-Map 视觉回环 | 本安装包默认关闭，可按需开启；切换到 STD 后会关闭 |
| RTAB-Map 全局位姿图优化 | 本安装包默认关闭，可按需开启；切换到 STD 后会关闭 |
| 相邻关键帧约束细化 | 本安装包默认关闭，可按需开启；切换到 STD 后会关闭 |
| STD 回环检测 | 仅 STD 后端有效，默认开启 |
| STD / GTSAM 历史位姿优化 | 仅 STD 后端有效，默认开启 |
| LiDAR 点云参与局部地图构建 | 默认关闭；关闭后仍使用 LiDAR / IMU 定位 |
| 输出格式 | 默认数据库与 PLY，可选择 PCD、PLY + PCD 或仅数据库 |

### 高级配置

点击窗口上方 **“高级配置”**，在对应页签编辑参数，然后点击“保存”。保存时会检查 YAML 格式和参数约束。

| 页签 | 修改内容 |
| --- | --- |
| `system` | 系统选项、配置引用和最终覆盖项 `overrides` |
| `sensors` | 输入话题、相机模式、雷达连接、坐标帧与时间偏移 |
| `extrinsics` | 相机—LiDAR、LiDAR—IMU 安装外参 |
| `fastlio` / `liosam` | 对应定位后端参数 |
| `std` | STD 同步、回环、历史位姿优化及场景配置路径 |
| `rtabmap` | RGB-D 同步、建图与地图导出参数 |
| `small_object` / `large_object` / `indoor_scene` | 对应场景的关键帧阈值和点云采样参数 |

话题映射示例：在 `sensors` 页签修改现有 `topics` 分组，保留其他设置。

```yaml
topics:
  lidar: /livox/lidar
  imu: /livox/imu
  rgb: /camera/rgb/image_raw
  depth: /camera/depth/image_raw
  camera_info: /camera/rgb/camera_info
```

`time_offsets` 的单位为秒，默认均为 `0.0`；有时间标定结果时再调整。安装外参的平移单位为米，RPY 单位为弧度；`T_parent_child` 将 child 坐标转换到 parent 坐标，旋转顺序为 `Rz(yaw) × Ry(pitch) × Rx(roll)`。设备安装方式变化后，应使用对应的标定结果。

### 场景参数

1.1.1 的默认 RGB-D 场景参数如下。在线体素和导出体素表示采样间距；这些数值用于 RTAB-Map 彩色重建，STD 激光地图使用自己的场景参数。

| 场景 | 关键帧检测率 | 平移阈值 | 旋转阈值 | 在线体素 | 导出体素 |
| --- | --- | --- | --- | --- | --- |
| 小物体 | 5 Hz | 0.01 m | 0.02 rad | 5 mm | 2 mm |
| 大物体 | 5 Hz | 0.05 m | 0.03 rad | 10 mm | 5 mm |
| 室内环境 | 3 Hz | 0.10 m | 0.05 rad | 30 mm | 20 mm |

例如，在 `small_object` 页签中调整：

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

较小的关键帧阈值和体素会增加数据量与计算开销。参数按“公共配置 → 所选场景 → `system.overrides`”应用；主界面中的同类选项以当前界面选择为准。修改后未生效时，检查所选场景和 `overrides`。

### 配置保存与迁移

用户配置保存在 `~/.config/korey_3dgs/settings.yaml`。高级配置支持保存、导出完整 YAML、导入 YAML 和恢复默认值。迁移到另一台电脑后，核对设备连接、文件路径、话题映射及安装外参。每次任务另存配置快照，后续修改不会改变已有任务记录。

## 版本更新记录

### 1.1.1 · 2026-12-02

- **启动动画**：新增与主界面深色风格一致的 Korey3DGS Logo 动画和加载页。
- **加载提示**：后台读取项目 YAML 配置与用户设置，显示“配置加载、ROS 环境、三维可视化”的步骤和进度。
- **就绪后进入主界面**：等待独立 ROS Master、RViz 及显示配置初始化成功，再自动显示最大化主窗口。
- **异常与退出处理**：启动失败时显示原因和可用的日志位置；支持点击“取消”或按 `Esc` 退出，等待正在执行的加载步骤结束并清理本次启动的进程。用户配置不可用时保留原文件并回退到项目默认配置。

### 1.1.0 · 2026-12-02

- 增加独立验证的 STD + GTSAM 离线后端，保留原有 FAST-LIO2 和 LIO-SAM。
- 新增纯激光输出、原始/优化完整轨迹、逐帧地图重建、回环与同步日志、显式最终化。
- RGB-D 采用两阶段重建并检查 RTAB-Map 最终节点位姿与最终外部轨迹的一致性，默认关闭 RTAB-Map 的额外回环/优化/邻接配准。
- STD 和静态 Ceres 2.1 随正式安装产物部署；系统 Ceres 不替换。对应源码在 `korey-3dgs_1.1.0_sources.tar.xz`，源码归档根目录的 `SOURCE_BUILD.md` 给出独立构建命令。
- STD 仅个人/学术免费及商业联系说明见安装目录 `share/std_detector/README.md`；商业分发需要单独审查授权。第三方许可证未删除。

### 1.0.2 · 2026-12-01

- **显示适配**：启动时默认最大化；根据窗口大小调整字体、控件与参数栏，支持高 DPI 显示和跨屏切换。
- **小屏操作**：地图工具栏可自动换行，参数区域支持滚动，缩小窗口后仍可访问建图控制项。
- **布局体验**：调整窗口大小时保留手动设置的参数栏比例；运行日志默认收起，可通过“运行日志”展开，增加地图可视空间。
- **小物体重建**：默认平移阈值由 `0.02 m` 调整为 `0.01 m`，旋转阈值由 `0.04 rad` 调整为 `0.02 rad`，提高关键帧采集密度。
- **版本与说明**：统一安装包、关于窗口及导出结果中的版本标识；更新安装、运行、参数修改与历史版本说明。

从旧版升级且已保存个人配置时，可在 `small_object` 页签手动采用上述新阈值，其余设置按实际需要保留。

### 1.0.1 · 2026-12-01

- 新增 Live 实时建图，可接入已运行的设备，也可在本机驱动可用时由软件启动设备。
- 提供实时输入检查、ROS Master 地址设置和停止保存流程，支持 Live / Bag 两种输入方式切换。
- 更新默认 RGB、深度话题为 `/camera/rgb/image_raw` 和 `/camera/depth/image_raw`，配套调整相机输入映射。
- 更新相机—LiDAR 默认外参，采用五视角联合标定结果，并明确相机机身与光学坐标转换关系。

### 1.0.0 · 2026-11-30

- 首次发布桌面版 ROS Bag 离线三维重建。
- 支持 FAST-LIO2、LIO-SAM 两种定位后端，以及小物体、大物体、室内三种场景。
- 提供 RGB-D 彩色稠密地图、视觉回环、位姿图优化与内嵌三维预览。
- 支持数据库、PLY / PCD 点云、关键帧和轨迹输出，以及配置导入、导出与任务日志。
