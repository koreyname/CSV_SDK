# CSV_SDK：相机、MID360S 与内置 IMU

本仓库保存 Astra Pro Plus 相机、Livox MID360S 雷达及内置 IMU 的 ROS1 源码、联合启动配置和迁移入口。支持的已验证环境为 **Ubuntu 20.04、x86_64、ROS1 Noetic、Bash**。相机与雷达驱动均包含当前机器实际使用的修改；不需要再从原厂仓库下载不同版本的驱动。

## 1. 在另一台主机安装

先安装 Ubuntu 20.04，并配置可用的 Ubuntu 与 ROS Noetic apt 软件源。ROS 安装方法参见 [ROS Noetic 官方安装说明](https://wiki.ros.org/noetic/Installation/Ubuntu)。然后在普通用户终端执行：

```bash
sudo apt-get update
sudo apt-get install -y git
mkdir -p "$HOME/my_work"
cd "$HOME/my_work"
git clone git@github.com:koreyname/CSV_SDK.git ROS_SDK
cd ROS_SDK

# 首次：安装依赖、配置 USB 权限，从源码重建 SDK2 和 ROS 工作区。
./scripts/setup.sh --install-deps --jobs 4
```

仓库可以克隆到其他目录；脚本根据自身位置计算路径，不依赖 `/home/korey`。如没有配置 GitHub SSH 密钥，公开仓库也可以使用 `git clone https://github.com/koreyname/CSV_SDK.git ROS_SDK`。

脚本会创建相对源码链接，构建本地 Livox SDK2、Viewer 兼容库以及全部 ROS 包。所有构建结果保存在仓库目录内。`--install-deps` 使用 `sudo` 安装系统依赖及 udev 规则；后续重新编译不需要这个参数：

```bash
./scripts/setup.sh --jobs 4
# 内存较小时使用：./scripts/setup.sh --jobs 2
```

不要从旧主机复制 `catkin_ws/build`、`catkin_ws/devel`、`MID360S/sdk_build`、`MID360S/sdk_install`，也不要复用旧目录中的绝对路径软链接。仓库已忽略这些生成文件。已有同名真实源码目录时，初始化脚本会报错保留数据，不会覆盖它。

### 安装或更新 korey_3DGS 桌面软件

克隆本仓库后，在普通用户终端执行：

```bash
cd "$HOME/my_work/ROS_SDK"
bash update
```

`update` 使用已配置的官方 `origin`（`koreyname/CSV_SDK`），快进拉取 `main`，在 `packcing/` 的已提交发布文件中按 Debian 版本规则选择适合本机架构的最新 `korey-3dgs` DEB，并核对包名、包内版本和 SHA256。校验通过后自动刷新 APT 软件源、安装依赖并安装软件；相同版本也会重新安装。按提示输入 sudo 密码即可，成功后运行 `korey-3dgs`。

只拉取仓库并校验最新包，暂不安装：

```bash
bash update --check
```

脚本要求当前为 `main` 且工作区没有未提交修改或未跟踪文件。本地有设备配置等修改时，会列出文件并停止，请先提交或自行备份处理。本地分支含未推送提交、分支无法快进、校验失败或已安装版本高于仓库版本时也会停止。

维护者发布新版本时，需要把安装包、对应源码归档、发布说明、依赖记录和 `SHA256SUMS` 一起提交并推送到官方 `main`。新脚本也须提交；其他主机才能通过 `git pull --ff-only origin main` 获得 `update` 入口。安装与参数说明见 [软件发布 README](packcing/README.md)。驱动源码重建使用上面的 `scripts/setup.sh`。

## 2. 配置设备

连接相机 USB，给雷达供电并连接有线网卡。相机权限规则安装后若仍打不开设备，重新插拔相机。

| 项目 | 当前默认值 |
| --- | --- |
| 雷达网卡的主机 IPv4 | `192.168.1.5/24` |
| 雷达 IPv4 | `192.168.1.124` |
| ROS 主机 UDP 端口 | `56101`、`56201`、`56301`、`56401`、`56501` |
| 雷达配置 | `livox_ros_driver2/config/MID360s_config.json` |

在新主机的 Ubuntu 网络设置中，为**实际接雷达的网卡**配置上述静态地址；直连雷达的连接通常不需要默认网关。网卡名称与旧主机可能不同，先执行 `ip -br -4 addr` 查看。脚本不会自动修改网卡地址、路由、防火墙或雷达固件。

如需更改主机 IP，必须同步修改雷达 JSON 的 `host_ip`。使用 Viewer 时，还需调整 `MID360S/config/viewer_network_config.json` 和 `MID360S/tools/viewer_ifaddrs_compat.c` 中用于优先选择雷达网卡的默认 IP，再重新运行初始化脚本编译兼容库。

## 3. 启动相机、雷达和 IMU

```bash
# 在仓库根目录执行；无需手动 source，也无需单独 roscore。
./start_sensors.sh

# 可选：仅雷达与内置 IMU。
./start_sensors.sh enable_camera:=false
```

按 `Ctrl+C` 停止。启动前关闭占用同一设备的其他驱动或 Viewer。

如需在其他终端使用 ROS 工具，在仓库根目录执行：

```bash
source /opt/ros/noetic/setup.bash
source catkin_ws/devel/setup.bash
rostopic hz /camera/rgb/image_raw /camera/depth/image_raw /livox/lidar /livox/imu
rostopic echo -n 1 /livox/imu/header/frame_id
```

主要坐标关系如下，平移单位为米，旋转 RPY 都为 0：

| TF | XYZ | 来源 |
| --- | --- | --- |
| `camera_link → livox_frame` | `(0, 0, 0.08)` | 当前安装临时值：雷达在相机正上方 8 cm |
| `livox_frame → imu_link` | `(0.011, 0.02329, -0.04412)` | MID360S 用户手册的内置 IMU 位置 |

点云消息使用 `livox_frame`，IMU 消息使用 `imu_link`。相机到雷达的临时外参需按新机器的实际安装或标定结果调整。RViz 将 Fixed Frame 设为 `camera_link`，添加 TF 和 PointCloud2；按以下格式选择雷达点云话题：

| 启动参数 | `/livox/lidar` 类型 | RViz 的 PointCloud2 话题 | 转换节点 |
| --- | --- | --- | --- |
| `xfer_format:=1`（当前默认） | `livox_ros_driver2/CustomMsg` | `/livox/lidar_points` | 自动启动 |
| `xfer_format:=0` | `sensor_msgs/PointCloud2` | `/livox/lidar` | 不启动 |

例如 `./start_sensors.sh xfer_format:=1` 可同时供算法读取原始 CustomMsg、供 RViz 查看标准点云。转换输出保留原消息的时间戳、坐标系和 XYZ，将 reflectivity 转为 intensity；逐点时间、tag、line 等信息仍在原 CustomMsg 中。没有 RViz 等输出订阅者时跳过逐帧转换。关闭雷达时也不启动转换节点。

`roslaunch livox_ros_driver2 mid360s.launch xfer_format:=1 rviz_enable:=true` 同样支持转换，并让随 launch 启动的 RViz 自动订阅对应话题。手动打开 RViz 时需根据上表选话题。更新源码后的首次使用需重新执行 `./scripts/setup.sh --jobs 4` 构建新增节点。

更多参数、单位、同步说明及故障排查见 [联合启动 README](catkin_ws/README.md)。其中历史测试记录中的绝对路径只描述原测试主机；迁移操作以本根 README 和初始化脚本为准。

## 4. 可选：恢复 Livox Viewer 2.5.5

ROS 联合启动不需要 Viewer。需要上位机时执行：

```bash
./scripts/setup.sh --with-viewer --jobs 4
./start_mid360s_viewer.sh
```

仓库内保留原版 Viewer ZIP，初始化时进行 SHA256 校验、解压，并应用带版本校验的现有兼容修正。Viewer ZIP 小于 GitHub 的 100 MiB 单文件限制；解压后超过 100 MiB 的可执行文件和原版备份不直接提交。恢复过程不需要额外下载 Viewer，也不需要 Git LFS。

`--with-viewer` 同时生成适合新路径的 `MID360S/LivoxViewer2.desktop`。图形界面运行需要主机具备可用的图形驱动和显示会话。本仓库的 ROS、Viewer 会话入口如下：

```bash
./mid360s.sh ros      # 单独启动原雷达入口；该入口未显式指定 IMU 帧名
./mid360s.sh viewer
./mid360s.sh status
./mid360s.sh stop
```

这些入口不与 `start_sensors.sh` 同时使用，以免设备冲突。Viewer 修正针对缓存中的指定版本，不自动应用到其他版本。

## 5. 仓库内容与测试

保留：两个 ROS 驱动源码、MID360S SDK2 源码、相机随附 OpenNI2 运行库、配置、联合 launch、迁移脚本、测试程序及 Viewer 原版 ZIP。

忽略：编译缓存、安装产物、解压后的 Viewer、编辑器数据、ROS 日志、采集数据、进程状态以及生成的桌面入口。相机源码按普通文件收录，克隆本仓库不需要递归拉取子模块。本机原有相机 Git 元数据未上传。

```bash
# 迁移初始化的文件保护、相对链接和参数检查（不连接硬件）。
/usr/bin/python3 -m unittest discover -s tests -v

# 更新脚本：临时 Git 仓库与真实 DEB 元数据，模拟 APT，不修改系统安装。
/usr/bin/python3 scripts/test_update.py

# 会话控制测试（测试后端与外部设备隔离，不停止真实 Livox 程序）。
/usr/bin/python3 -m unittest discover -s MID360S/tests -v

# 完成构建后检查真实驱动的 IMU 发布逻辑，不打开雷达硬件。
source /opt/ros/noetic/setup.bash
source catkin_ws/devel/setup.bash
/usr/bin/python3 catkin_ws/validation/check_imu_frame.py
```

迁移验证采用“新目录干净克隆 → 从随附源码重建 SDK2 和 ROS 包 → 恢复 Viewer → 检查 launch 与 IMU 消息”的方式。它验证路径及仓库内容的完整性，不等于在另一台全新操作系统上安装全部系统软件；目标主机仍需满足第 1、2 节的系统、USB 和网络条件。

本次具体结果见 [干净检出迁移验证记录](docs/MIGRATION_VALIDATION.md)。

第三方来源和许可见 [THIRD_PARTY.md](THIRD_PARTY.md)。
