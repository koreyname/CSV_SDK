# Astra Pro Plus SDK 时间戳源码分析与运行时验证报告

审计日期：2026-11-29（Asia/Shanghai，UTC+8）。项目：`/home/korey/my_work/ROS_SDK`。实际设备返回型号 **Orbbec Astra Pro Plus**，序列号 `ACRF3530031`。本报告依据本机源码、实际加载的 ELF 库、USB/V4L2 只读查询，以及本次新采集的约 120 秒 ROS 数据。

**结论：目前可以确认图像处理链保留时间戳，但不能确认系统已实现采集时刻的多传感器同步。RGB 实际采用主机回调时间；Depth/IR 采用 OpenNI 时间加滑动中值映射，再减 33 ms。当前配置不能直接作为 FAST-LIVO2 的可靠时间同步基础。**

本次还有两个实际运行障碍：3600 张原始 Depth 图像的载荷均为全零；Livox 进程存在，但没有发布点云或 IMU，故未完成相机—雷达—IMU 的联合运行验证。不能把“相机约 30 Hz、时间戳有序”当成“可以建图”的验收结果。

## 0. 证据等级、操作边界与结论摘要

文中采用四种标记：

- **[源码确认]**：本地实现直接支持；对没有本机完整源码的依赖，明确区分同版本源码、上游参考源码与本机二进制。
- **[实验确认]**：本次设备、进程、消息或二进制检查实际观察到的事实，仅覆盖本次窗口。
- **[合理推断]**：由已有证据推导，但未直接观测相应物理事件。
- **[暂时未知]**：没有足够证据；不按变量名称或产品系列名称补全结论。

| 关键问题 | 本次结论 | 等级 |
|---|---|---|
| RGB 是设备曝光时间戳吗？ | 当前实际路径是主机 `ImageCallback` 入口附近的 ROS 时间，早于 MJPEG 解码与发布，晚于 libuvc 收齐、复制该帧 | 源码确认、实验佐证 |
| `capture_time` 怎样赋值？ | 实际 libuvc 0.0.6 的流结构 `calloc` 清零；组帧代码未填写该字段，保留为零 | 同版本源码确认、本机二进制核对 |
| `ros::Time::now()` 回退是否发生？ | 本次 3575 个 RGB 样本均可判定经过回退路径，见 3.3 节的单位范围判别 | 源码确认、实验确认 |
| 微秒/纳秒错误？ | 存在：`tv_usec` 被直接作为 ROS 的纳秒参数；当前被零值回退掩盖 | 源码确认 |
| `timestamp_method=start` 生效吗？ | 不生效；参数枚举存在，运行代码没有读取它来选择时间来源 | 源码确认 |
| 固定 -33 ms 是曝光补偿吗？ | 无依据确认；只能确认它是固定向前平移，初始提交已带该默认值 | 源码确认；物理含义未知 |
| 独立 UVC RGB 应用 `color_time_offset` 吗？ | 不应用；该偏移只在 OpenNI Color 回调中使用 | 源码确认 |
| RGB 矫正改变时间戳吗？ | 不改变；3575 对继承关系核验一致，另有 3 对独立像素重建匹配，均差 0 ns | 源码确认、实验确认 |
| 本机 Depth 配准后改为 RGB 时间吗？ | 不改；仍是 Depth 时间。注意两条指定 Depth 话题都是同一 OpenNI 输出帧的派生发布 | 源码确认、实验确认 |
| 有设备时钟漂移补偿吗？ | ROS 层有不断更新的中值偏移；没有估计频率比例的仿射时钟模型，也没有外部授时闭环 | 源码确认 |
| 能直接认定 FAST-LIO2 + RTAB-Map 可用吗？ | 不能。时间链可支持后续适配，但本次 Depth 无有效数据，Livox 无流，未运行建图验收 | 实验确认、工程判断 |
| FAST-LIVO2 基础是否充分？ | 不充分；缺少已验证的图像采集时刻、跨传感器时间标定和有效联合数据 | 工程判断 |

**操作边界说明。** 没有修改现有 SDK 源码、配置文件、相机标定文件、网络或系统授时配置；没有调用任何设置服务、动态配置写接口、`rosparam set`、相机流 IOCTL、USB reset，也没有编译、替换库或重启驱动。相机由用户自行启动；审计只注册订阅、读取参数/进程/设备信息，少量查询 `get_*` 服务。

**但无法声称硬件参数在整个验证期间完全未变化。** 当前 SDK 是按订阅者懒启动的；首次订阅触发驱动自己执行 `Stop/Start → ReconfigureCallback → uvc_set_*`。现场可见 UVC 控制读数变化，驱动也自行回写了若干 ROS 动态参数，详见 7.3 节。本次没有发送这些设置请求；发现后没有再主动重启驱动，也未擅自“恢复”参数。若“不得改变参数”必须包含这类驱动内部副作用，则当前 SDK 在没有持续既有消费者时，普通实时订阅无法保证严格无副作用，需要先实施经确认的最小调试方案。

## 1. 项目结构与实际运行环境

### 1.1 目录与工作空间

**[源码确认、实验确认]** 当前父仓库提交为 `aa818b9`，远端为 `git@github.com:koreyname/CSV_SDK.git`。相机代码缓存的厂商历史 HEAD 为 `2724b8d763e46bb282e32aaa8ab610dd83f86a64`。本机关键 `camera_driver.cpp`、`astra_driver.cpp`、`astra_device.cpp`、`astra_frame_listener.cpp`、`Astra.cfg` 与这个厂商 HEAD 的内容相同。

```text
/home/korey/my_work/ROS_SDK/
├── ros_astra_camera/                   Astra ROS 1.0.5 源码
│   ├── src/libuvc_camera/              独立 UVC RGB 驱动
│   ├── src/astra_{driver,device,frame_listener,timer_filter}.cpp
│   ├── cfg/{Astra,UVCCamera}.cfg       两套独立动态配置
│   ├── launch/astraproplus.launch
│   ├── launch/includes/               含 device.launch.xml
│   ├── include/openni2/               OpenNI API 头文件
│   ├── include/openni2_redist/{x64,arm,arm64}/
│   │   └── x64/{libOpenNI2.so,OpenNI2/Drivers/liborbbec.so,...}
│   └── cmake-build-debug/             另一套构建目录；本次未加载
├── catkin_ws/
│   ├── src/astra_camera -> ../../ros_astra_camera
│   ├── src/livox_ros_driver2 -> ../../livox_ros_driver2
│   ├── src/sensor_bringup/launch/camera_lidar_imu.launch
│   ├── build/astra_camera/            实际 catkin 构建依赖与对象文件
│   ├── devel/lib/astra_camera/camera_node
│   ├── devel/lib/libastra_{camera_nodelet,driver_lib,wrapper}.so
│   └── validation/                    已有验证记录，本次没有覆盖
├── livox_ros_driver2/                 Livox ROS 驱动源码
├── MID360S/{Livox_SDK2,sdk_install,config,Viewer,...}
├── docs/、scripts/、script/、tests/、vendor_assets/
└── .git/vendor-backups/ros_astra_camera.git/  厂商历史备份
```

排除 `.git` 后盘点到 2277 个实际文件；`ros_astra_camera` 368 个、`catkin_ws` 1421 个、`MID360S` 362 个、`livox_ros_driver2` 107 个。完整文件/大小清单保存在独立证据目录的 `sdk_inventory.tsv`，避免在正文列出生成代码与全部构建缓存。

### 1.2 系统与 ROS

**[实验确认]**

| 项目 | 实际值 |
|---|---|
| 系统/架构 | Ubuntu 20.04.6 LTS，x86_64 |
| 内核 | 5.15.0-67-generic |
| ROS | Noetic；`roscpp` 1.17.4 |
| Master | `http://localhost:11311`；开始检查时未启动，用户随后启动 |
| 工作空间首选路径 | `/home/korey/my_work/ROS_SDK/catkin_ws/devel` |
| `rospack find astra_camera` | `catkin_ws/src/astra_camera`，实路径为本项目 `ros_astra_camera` |
| libuvc | Ubuntu `libuvc0` / `libuvc-dev` 0.0.6-1 |
| image_proc / depth_image_proc | 1.17.0，安装于 `/opt/ros/noetic` |
| image_geometry / rgbd_launch | 1.16.2 / 2.4.0 |
| 系统还安装的 OpenNI2 | `libopenni2-0` 2.2.0.33+dfsg-13build1，**并非本次加载的相机库** |
| ROS 时间模式 | `/use_sim_time` 未设为 true；采用系统时间 |
| 系统授时状态 | `NTPSynchronized=no`；timesyncd 进程存在；未见 ptp4l/phc2sys 进程 |

最后一行只能说明没有取得系统已同步的证据，不能由此断定主机当前绝对时钟误差。即使主机 NTP 同步，也不会自动把 USB 到达时间变成曝光时间。

### 1.3 正在运行的程序与实际库

**[实验确认]** 使用 ROS XML-RPC 查询 PID，再检查 `/proc/<pid>/exe`、`cmdline`、`maps`；没有把 `ldd` 的预测结果当成实际加载结果。

| ROS 对象 | PID | 实际程序/加载内容 |
|---|---:|---|
| `/camera/astraplus` | 1064081 | `/home/korey/my_work/ROS_SDK/catkin_ws/devel/lib/astra_camera/camera_node` |
| `/camera/camera_nodelet_manager` | 1064082 | `/opt/ros/noetic/lib/nodelet/nodelet`；加载本工作区三项 `libastra_*.so` |
| `/camera/driver` | 1064083 | nodelet 加载请求进程；真正的驱动代码运行于 manager 1064082 |
| `/livox_lidar_publisher2` | 1064187 | 本工作区 `devel/lib/livox_ros_driver2/livox_ros_driver2_node`；本次无数据话题发布 |

相机进程实际映射到：

```text
/usr/lib/x86_64-linux-gnu/libuvc.so.0.0.6
/usr/lib/x86_64-linux-gnu/libusb-1.0.so.0.2.0
/home/korey/my_work/ROS_SDK/catkin_ws/devel/lib/libastra_camera_nodelet.so
/home/korey/my_work/ROS_SDK/catkin_ws/devel/lib/libastra_driver_lib.so
/home/korey/my_work/ROS_SDK/catkin_ws/devel/lib/libastra_wrapper.so
/home/korey/my_work/ROS_SDK/ros_astra_camera/include/openni2_redist/x64/libOpenNI2.so
/home/korey/my_work/ROS_SDK/ros_astra_camera/include/openni2_redist/x64/OpenNI2/Drivers/liborbbec.so
/home/korey/my_work/ROS_SDK/ros_astra_camera/include/openni2_redist/x64/OpenNI2/Drivers/libOniFile.so
/opt/ros/noetic/lib/libimage_proc.so
/opt/ros/noetic/lib/libdepth_image_proc.so
```

`get_version` 返回驱动 `1.0.5`、核心 `Standard 2.3.0 (Build 84-beta4)-Linux-x86 (Nov 27 2026 14:37:18)`。不能用系统 apt OpenNI 版本代替这个实际库版本。

**[源码确认、二进制核对]** `CMakeLists.txt:102–106,130–134,197–205` 指定厂商 OpenNI 目录并链接 libuvc；构建目录 `DependInfo.cmake:8` 指向本项目相机源码。RGB ELF 的 DWARF 编译路径也指向该工作区；实际回调反汇编 `0x20249–0x202a9` 与本地取 `tv_sec/tv_usec`、零值判断及 `ros::Time::now()` 完全对应。由此确认本报告涉及的关键时间戳路径与运行程序一致；没有重新编译做整个程序的逐字节可重复构建。

主要文件 SHA-256：

```text
camera_node:
f2309f973475bf0d63f80200b393e58559b409f2195c0b980f81c0ad29f06180
libuvc.so.0.0.6:
1d26bb0b78b8925385bebe999f5558f0559826e5ed5d6f1709808d3c346a570a
厂商 libOpenNI2.so:
2487747ea3c09e648db3f3ecc2bc4098d24723f08559d56807f00030260e43d8
厂商 liborbbec.so:
187968c0b674e08820360e99d77ce1d78a824376f3b729e603e4856482eba02f
```

## 2. 关键源码定位索引

以下均为本次核查的绝对路径与行号。外部依赖源码保存至独立证据目录，版本和证据强度在备注中说明；源码快照也已保存，便于将来系统升级后复核。

| 编号 | 文件绝对路径与行号 | 核查内容 |
|---|---|---|
| S1 | `/home/korey/my_work/ROS_SDK/ros_astra_camera/src/libuvc_camera/camera_driver.cpp:365–369,492–494,684–685` | RGB 时间、回退、发布及 libuvc 回调注册 |
| S2 | 同文件 `:138–148,256–275,300–361` | 按订阅开流与自动控制写入 |
| S3 | 同文件 `:151–185,325–328,520–524` | 曝光服务及单位转换 |
| S4 | `/home/korey/my_work/ROS_SDK/ros_astra_camera/cfg/UVCCamera.cfg:53–61,80–95` | 无实际选择逻辑的时间戳枚举、曝光配置 |
| S5 | `/home/korey/my_work/ROS_SDK/ros_astra_camera/src/astra_frame_listener.cpp:40–95,147–148` | OpenNI 时间读取、中值映射、回调 |
| S6 | `/home/korey/my_work/ROS_SDK/ros_astra_camera/src/astra_timer_filter.cpp:43–56,75` | 最近 15 个样本，中位数及清空 |
| S7 | `/home/korey/my_work/ROS_SDK/ros_astra_camera/src/astra_device.cpp:123–125,654–675,1054–1059` | 各流独立 listener、OpenNI 配准/同步、计时开关 |
| S8 | `/home/korey/my_work/ROS_SDK/ros_astra_camera/src/astra_driver.cpp:644–646,670,737–753,887–941,1395–1422` | 偏移调用链、配准标志、Depth 派生图 |
| S9 | `/home/korey/my_work/ROS_SDK/ros_astra_camera/cfg/Astra.cfg:135–152` | 三路 -0.033 s、设备时间默认 true |
| S10 | `/home/korey/my_work/ROS_SDK/ros_astra_camera/include/openni2/OpenNI.h:508–518,845–856` | `getTimestamp` 的微秒约定与 OniFrame 引用 |
| S11 | `/home/korey/my_work/ROS_SDK/ros_astra_camera/include/openni2_redist/x64/OpenNI2/Drivers/orbbec.ini:9–13,52–56` | 时间源默认 Firmware，配准策略可由库选择 |
| S12 | `/home/korey/my_work/ROS_SDK/ros_astra_camera/launch/astraproplus.launch:25–54,65–85,118–132` | 独立 UVC、默认配准与处理组合 |
| S13 | `/home/korey/my_work/ROS_SDK/ros_astra_camera/launch/includes/device.launch.xml:30–52` | Driver nodelet 及话题 remap |
| S14 | `/opt/ros/noetic/share/rgbd_launch/launch/includes/rgb.launch.xml:35–42` | RGB 矫正输入输出 |
| S15 | `/opt/ros/noetic/share/rgbd_launch/launch/includes/depth_registered.launch.xml:28–38,64–74` | 软件配准分支与当前硬件配准处理分支 |
| S16 | `/home/korey/my_work/astra_timestamp_audit_20261129_084509/external/libuvc_v0.0.6_stream.c:454–474,552–560,779–786,1055–1059,1069–1107` | 清零、PTS/SCR、组帧、未填写 capture_time |
| S17 | `/usr/include/libuvc/libuvc.h:439–452`；`/opt/ros/noetic/include/ros/time.h:136–138,181–183` | timeval 字段与 ROS 纳秒构造器 |
| S18 | `/home/korey/my_work/astra_timestamp_audit_20261129_084509/external/image_proc_1.17.0_rectify.cpp:113–158` | 同安装版本标签：透传或复制输入 Header |
| S19 | `/home/korey/my_work/astra_timestamp_audit_20261129_084509/external/depth_image_proc_1.17.0_register.cpp:166–195` | 同安装版本标签：Depth stamp、RGB frame_id |
| S20 | `/home/korey/my_work/astra_timestamp_audit_20261129_084509/external/depth_image_proc_1.17.0_convert_metric.cpp:89–100` | 同安装版本标签：复制完整 Header |
| S21 | `/home/korey/my_work/astra_timestamp_audit_20261129_084509/external/pinhole_camera_model.cpp:336–354,538–546` | image_geometry 1.16.2 的矫正与 CV_16SC2 映射 |
| S22 | `/home/korey/my_work/astra_timestamp_audit_20261129_084509/external/OpenNI2_ref_XnFrameStreamProcessor.cpp:89–129` | 上游参考；本机相关分支已用反汇编核对，非同版本完整源码 |
| S23 | `/home/korey/my_work/astra_timestamp_audit_20261129_084509/external/OpenNI2_ref_XnDataProcessor.cpp:84–99,127–199,217–236` | 上游参考的设备 tick 展开与微秒转换 |
| S24 | `/home/korey/my_work/astra_timestamp_audit_20261129_084509/external/OpenNI2_ref_XnIRProcessor.cpp:315–338` | 上游 IR 特殊回退；本机二进制存在同类分支 |

安装包校验 `dpkg -V libuvc0 libuvc-dev ros-noetic-image-proc ros-noetic-depth-image-proc` 无差异输出。下载的 Ubuntu `libuvc_0.0.6-1.debian.tar.xz` 仅有 `soversion.patch`，没有时间戳补丁。`image_proc/depth_image_proc` 使用安装版本对应的上游标签并结合加载路径、包校验与运行数据验证；没有宣称拿到了 ROS 构建服务器的完整构建环境。

## 3. RGB 时间戳：实际赋值过程

### 3.1 从 USB 到 ROS 的流程

**[源码确认、本机二进制核对]**

```mermaid
flowchart TD
    A["RGB 传感器曝光与读出：物理事件时刻未知"] --> B["UVC USB payload"]
    B --> C["libuvc 解析 FID/EOF，组装图像"]
    B --> D["可选 PTS/SCR 字段解析到私有成员"]
    D --> E["保存 hold_pts / hold_last_scr"]
    E --> F["没有接到 capture_time 或 ROS 时钟映射"]
    C --> G["calloc 清零的 strmh.frame"]
    G --> H["_uvc_populate_frame：不填写 capture_time"]
    H --> I["_uvc_user_caller 调用 SDK ImageCallback"]
    I --> J["构造 ros::Time sec, usec：存在单位错误"]
    J --> K{结果是否为 0}
    K -->|本机正常路径：是| L["ros::Time::now：主机回调入口时间"]
    K -->|若未来 capture_time 有效| M["潜在微秒被当作纳秒"]
    L --> N["MJPEG 解码、图像复制、获取相机信息"]
    M --> N
    N --> O["Image 和 CameraInfo stamp = timestamp"]
    O --> P["/camera/rgb/image_raw"]
    P --> Q["image_proc rectify：继承输入时间戳"]
    Q --> R["/camera/rgb/image_rect_color"]
```

S16 的具体赋值关系如下：

1. `uvc_stream_open_ctrl` 在 `stream.c:779` 使用 `calloc(1, sizeof(*strmh))`。嵌入的 `strmh->frame.capture_time` 因而初始为 `{0,0}`。
2. `_uvc_process_payload` 在 `:552–560` 按 payload flags 读取可选 PTS、SCR。`:464–465` 将值保存到等待交付的私有成员。没有把它们写入 `uvc_frame_t.capture_time`。
3. `_uvc_populate_frame` 在 `:1069–1107` 填尺寸、格式、sequence、载荷；`:1099–1100` 留着待设置帧时间的 TODO。该字段没有实际赋值语句。
4. `_uvc_user_caller` 在 `:1055–1059` 先组装 frame，再调用用户回调。
5. SDK S1 在回调一开始取出字段，零值时用 ROS 当前时间，随后才加锁、解码和处理图像，最后 `:492–494` 赋给图像与 CameraInfo 并发布。

本机 stripped libuvc 的 `_uvc_populate_frame` 没有可直接使用的符号名；不能把一次“按符号反汇编但没有输出指令”当成证明。本次从导出的 `uvc_stream_get_frame` 调用追到实际内部地址 **0xc2f0**。这个函数确实没有写 capture_time；回调线程代码位于 **0xc380**。实际 `uvc_stream_open_ctrl` 在 **0xbdb6** 调用 `calloc`。`frame` 位于流结构偏移 `0x740`，capture_time 两成员位于 `0x770/0x778`。完整指令保存在证据中的 `libuvc_populate_binary.txt`、`libuvc_alloc_binary.txt`。

因此这里不是“名称叫 capture_time，所以来自设备”；当前正常路径根本没有可用的 capture_time。

### 3.2 时间戳对应什么事件

**[源码确认]** RGB 最终戳对应 libuvc 完成该帧组装后，SDK 用户回调开始执行附近的**主机 ROS 时间**。它不直接对应曝光开始、曝光结束、第一 USB 包接收或最后一个 USB 包的内核时间，也不是实际 `publish()` 调用时间。

从曝光到这个时刻之间，包含传感器读出、设备缓存/编码、USB 传输、libusb/libuvc 调度、帧拷贝和回调调度。各部分数值没有在当前数据接口中提供。`recv_time - header.stamp` 只包含打戳以后到本次订阅回调的延迟，不能拿它估算全部曝光到主机延迟。

### 3.3 微秒/纳秒错误与回退的实验依据

S1 的原句：

```cpp
ros::Time timestamp = ros::Time(frame->capture_time.tv_sec,
                                frame->capture_time.tv_usec);
if (timestamp == ros::Time(0)) {
  timestamp = ros::Time::now();
}
```

**[源码确认]** POSIX `timeval.tv_usec` 单位为微秒；S17 的 ROS 二参数构造器第二参数为纳秒。因此如果这个字段以后变为有效值，单位应转换为 `tv_usec * 1000`。例如 `tv_usec=500000` 本来表示 0.5 秒，原代码表示 0.0005 秒，误差为 -499.5 ms。此错误不是固定 -33 ms，不能用一个固定 offset 正确补偿；还可能产生每秒小数部压缩/边界跳跃。

**[实验确认，结合源码判别]** 本次 3575 个 RGB 原始消息，时间戳纳秒部分**全部不小于 1,000,000 ns**。若经过当前未乘 1000 的非回退分支，合法 `tv_usec` 必在 `0..999999`，写入 ROS 的纳秒部分必小于 1,000,000。结合实际加载库的零初始化与未赋值，可判定本次样本均经过 `ros::Time::now()` 回退。这没有依赖 rosbag 记录时间，也没有插桩或读取进程帧内存。

### 3.4 PTS/SCR 与设备到主机映射

| 问题 | 结论 | 等级 |
|---|---|---|
| libuvc 是否解析 PTS？ | 解析 flags bit 2 对应的 32 位字段到 `strmh->pts` | 源码确认 |
| 是否解析 SCR？ | 读取 flags bit 3 对应字段的 STC 部分到 `last_scr`；SOF token 计数仍是 TODO | 源码确认 |
| 是否把这些计数转为 Unix/ROS 时间？ | 本版本这条路径没有该映射，也没有填 capture_time | 源码确认 |
| 相机是否实际传送有效 PTS/SCR？ | 本次没有 USB payload 捕获，不能由解析代码或描述符证明 | 暂时未知 |
| USB 描述符提供什么线索？ | RGB UVC 1.00，声明 `dwClockFrequency=15 MHz` | 实验确认 |
| 这个 15 MHz 就能保证有效设备时间吗？ | 不能；仍须验证 payload 存在、计数变化、单位、回绕、与采集事件的关系 | 暂时未知 |

本机 `/sys/kernel/debug` 与 tracing 为 root-only；未提升权限、加载 usbmon 模块或修改 ptrace 策略。是否存在可用 PTS/SCR 需要下一阶段最小化采样，见第 11 节。也不能把其他 libuvc 新版本、OrbbecSDK v2 的 global timestamp 功能套用到本机这套 OpenNI/UVC 驱动。

### 3.5 `timestamp_method` 实际没有选择作用

**[源码确认]** S4 定义 `pub/start/stop/hostrcpt` 四种字符串，S12 设置 `start` 并注释为帧开始。但检索源码，只有配置定义和 launch 出现该参数；`ImageCallback`、`OpenCamera` 没有根据它切换行为，注册回调时也没有传入相应时间策略。修改这个参数可能因动态配置的 close 标记导致开流重启，却不会实现所标称的曝光开始/结束时间选择。

Depth/IR 配置没有这个选择器；它们受 `use_device_time` 控制。两个参数不能混为一谈。

## 4. Depth 与 IR 时间戳

### 4.1 OpenNI 返回值的来源与边界

**[源码确认]** S10 的 `getTimestamp()` 直接返回 `m_pFrame->timestamp`。API 约定单位为**微秒**，零点由实现定义；同一个 OpenNI device 的流具有共同零点的接口约定。`readFrame()` 调 `oniStreamReadFrame`，再保存返回的 OniFrame 引用；不是在这个 getter 里调用主机当前时间。

**[二进制核对、合理推断]** 本项目未附 `liborbbec.so` 对应的完整传输/固件源码。本次进一步核查实际库的本地符号与指令：

- `XnFrameStreamProcessor::OnEndOfFrame`：`0x57300`。默认设备时间分支从末包头 `pHeader+8` 取 32 位计数，经虚函数转换，在 `0x573bf` 写入 OniFrame 的 timestamp 成员。
- `XnDataProcessor::CreateTimestampFromDevice`：`0x84b20`。能看到全局参考、设备计数差、32 位回绕展开及除以设备频率的逻辑。
- 主机时间分支在首包处理时保存 `GetHostTimestamp()`，帧完成时选用它；不是无条件使用设备计数。
- `XnOniStream::OnNewStreamDataEventHandler`：`0x39010`，将帧交给注册的新帧回调。

S11 的 `HostTimestamps=0` 为注释说明的默认 Firmware 来源；本地驱动没有调用这个厂商属性去覆盖它。因此**当前 Depth 来源为设备固件计数是有根据的推断**。本次没有从进程里直接读取该属性的运行值，也没有逐帧记录原始包计数，不能把该推断升级为物理采样事件的实验确认。

S22、S23 的上游 OpenNI2 参考实现分别展示“末包固件时间/首包主机时间”的选择及微秒转换；本机上述关键分支与之相符。参考源码不是本机厂商二进制的完整同版本源码，不能用参考源码行号冒充本机闭源实现的源码行号；本机库只能给符号/地址及反汇编证据。

**[暂时未知]** 固件末包携带的计数到底锁存在曝光开始、结束、传感器帧边界还是其他固件事件，未取得该型号固件协议说明。**“从最后一个 USB 包读取时间字段”不等于“该字段表示 USB 最后一个包的接收时间”**，更不能等同曝光结束。

### 4.2 `use_device_time` 和中值映射计算

**[源码确认]** 完整调用链：

```text
Astra.cfg.use_device_time（默认 true）
→ AstraDriver::configCb:670
→ applyConfigToOpenNIDevice:753
→ AstraDevice::setUseDeviceTimer:1054–1059
→ 每个 AstraFrameListener::setUseDeviceTimer:52–57
→ AstraFrameListener::onNewFrame:66–89
```

设第 i 帧 OpenNI 时间为 `u_i`（微秒），listener 中 `readFrame()` 之后的 ROS 当前时间为 `h_i`（秒）：

```text
d_i = u_i / 1,000,000
o_i = h_i - d_i
b_i = median(o_j)，j 为当前流最近最多 15 个样本
t_i = d_i + b_i
t_Depth = t_i + depth_time_offset
t_IR    = t_i + ir_time_offset
```

`use_device_time=false` 时不做上面映射，直接 `t_i=h_i`，随后仍应用相应固定偏移。这个 ROS 参数**只控制 wrapper 是否使用 OpenNI timestamp**，不负责修改厂商底层的 `HostTimestamps` 来源。

### 4.3 两路流程图

```mermaid
flowchart TD
    A["Depth / IR 设备数据包"] --> B["厂商 liborbbec 组帧"]
    B --> C{底层 HostTimestamps 模式}
    C -->|默认 Firmware| D["末包内设备 tick：展开回绕、换算微秒"]
    C -->|Host| E["首包处理时主机相对时间"]
    D --> F["OniFrame.timestamp"]
    E --> F
    F --> G["oniStreamReadFrame / VideoFrameRef.getTimestamp"]
    G --> H{ROS use_device_time}
    H -->|true| I["设备秒 + 最近 15 个主机减设备差值的中值"]
    H -->|false| J["readFrame 后 ROS now"]
    I --> K["独立流的 ROS Image stamp"]
    J --> K
    K --> L["Depth：depth_time_offset = -0.033 s"]
    K --> M["IR：ir_time_offset = -0.033 s"]
    L --> N["同一帧 16UC1 与 32FC1 派生输出"]
    M --> O["/camera/ir/image"]
```

### 4.4 滤波、共享时钟与漂移

**[源码确认]** 中值滤波器保留最近 15 个偏移样本，排序后取 `size/2` 元素；偶数样本阶段取上中位数。它能降低部分回调调度抖动的影响，约 30 Hz 时窗口覆盖约半秒。首帧只有一个样本，映射结果就是该帧 `ros_now`。它没有测量 USB 单向时延，得到的偏移包含到达/回调延迟的中值。

每路 listener 拥有自己的滤波器；S7 `:123–125` 分别创建 IR、Color、Depth listener。即使底层共用设备计数，映射到 ROS 后仍可能因两路延迟不同而产生相对偏差。调用 `setUseDeviceTimer(true)` 会清空滤波器；S8 每次应用动态配置都会调用它，即使时间开关本身没变。

| 时钟问题 | 判定 |
|---|---|
| Depth 与 IR 是否具有共同设备时基？ | OpenNI API 有同设备共同零点约定；厂商二进制有共用全局参考的逻辑。实际偏差及曝光同步未直接测量 |
| IR 是否始终是设备计数？ | **不能保证**。S24 的参考实现说明 Depth 关闭时的 IR 固件计数问题；本机 `XnIRProcessor::CreateTimestampFromDevice` 在 `0x774e0`、`XnUncompressedIRProcessor` 在 `0x407d0` 均存在“固件流状态分支，否则用主机高分辨率时间”的逻辑 |
| 本次 IR 是否进入特殊主机分支？ | 本次同时开 Depth/IR；但未读取私有流模式/原始帧时间，具体分支暂时未知 |
| UVC RGB 与 OpenNI Depth/IR 是否共享设备时钟？ | 当前驱动没有共享计数或统一映射；独立 USB 接口、独立 UVC 路径，不存在已证明的共同采集时间轴 |
| 是否补偿时钟漂移？ | 滑动中值偏移会间接跟随慢变化，但没有估计比例 `a` 的 `t_host=a*t_device+b` 模型；未见 PTP/PPS 闭环或长期漂移标定 |

底层设备计数回绕处理与 ROS 中值偏移，都不能自动证明“相机—MID-360S—IMU 已同步”。

## 5. 固定 -33 ms 补偿机制

### 5.1 参数到消息的完整链路

**[源码确认、实验确认]**

| 参数 | 当前 ROS 值 | 代码路径 | 对本机实际图像的作用 |
|---|---:|---|---|
| `/camera/driver/color_time_offset` | -0.033 s | S9 → S8 `:645` → `newColorFrameCallback:904` | 只作用于 OpenNI Color；本机独立 UVC RGB 不经过此回调 |
| `/camera/driver/depth_time_offset` | -0.033 s | S9 → S8 `:646` → `newDepthFrameCallback:915` | 作用于 Depth，随后 raw/浮点两输出共同继承 |
| `/camera/driver/ir_time_offset` | -0.033 s | S9 → S8 `:644` → `newIRFrameCallback:893` | 作用于 IR |

参数由动态配置服务器读取、进入 `configCb` 保存为 `ros::Duration`，在帧回调中与已有 stamp 相加。负值将消息的数值时间前移；不改变曝光、USB 传输或回调实际发生时间。

### 5.2 默认数值的依据

**[源码确认]** 本地厂商 Git 历史 `git log -S '0.033' -- cfg/Astra.cfg` 指向初始提交：

```text
1050cf3c0834bd655ee13f648442c19809e9ef54
2021-06-29，wuhao@orbbec.com，initial commit
```

该提交已包含三项 `-0.033`；参数说明仅称图像时间偏移，README/CHANGELOG 和这段历史没有给出曝光、USB 延迟实测或型号标定说明。

**[合理推断]** 33 ms 数值接近 30 Hz 的一帧周期，可能具有历史默认补偿背景。**[暂时未知]** 不能据此认定它准确补偿“一帧传输”“曝光结束到开始”或 Astra Pro Plus 的特定延迟。其设计依据、适用帧率和误差预算均未知。

### 5.3 重复补偿与当前一致性

**[源码确认]** 本机每个 Depth/IR 发布回调各加一次固定偏移；Depth 转浮点、image_proc 矫正不再加。当前已运行的图像路径没有发现二次添加这三个偏移。

**[合理推断]** 后续如果在 ROS 中继、算法配置或离线数据中再次减去 33 ms，可能重复补偿。尤其不能以 `/camera/driver/color_time_offset=-0.033` 推定 RGB 已经减过；它实际没有减过。FAST-LIVO2 的 `img_time_offset`、`exposure_time_init` 若启用，还需要按实际代码符号统一计算总偏移，不能叠加几个“经验值”。

当前参数和 Depth/IR 的代码行为一致；`color_time_offset` 的参数存在性与独立 UVC RGB 的实际行为不一致于直觉。`timestamp_method=start` 的语义同样与运行行为不符。

## 6. 图像矫正与深度配准：哪些时间保持不变

### 6.1 当前实际话题拓扑

**[源码确认、实验确认]** 实际 nodelet 列表包含 `rgb_rectify_color`、`depth_rectify_depth`、`depth_registered_rectify_depth` 以及 metric/point cloud nodelet；**没有加载 `depth_image_proc/register`**，因为当前配置采用 OpenNI 配准分支。

```mermaid
flowchart LR
    U["独立 UVC camera_node"] --> R["/camera/rgb/image_raw：rgb8"]
    R --> RC["image_proc/rectify"]
    RC --> RR["/camera/rgb/image_rect_color：rgb8"]
    O["OpenNI Depth 输出：配准开关已开启"] --> L["AstraFrameListener：映射时间"]
    L --> D["newDepthFrameCallback：减 33 ms"]
    D --> DR["/camera/depth/image_raw：16UC1"]
    D --> CV["rawToFloatingPointConversion：复制 Header"]
    CV --> DG["/camera/depth_registered/image_raw：32FC1"]
    DG --> DC["image_proc/rectify：继承 Header"]
    DC --> DGR["/camera/depth_registered/hw_registered/image_rect_raw"]
```

S8 `:195–232` 中两项 Depth publisher 都在 `depth` NodeHandle 下；S13 `:52` 把 `depth/image` remap 为 `depth_registered/image_raw`。S8 `:935–941` 发布整数图后从同一个 `image` 生成浮点图，S8 `:1401` 明确复制整个 Header。

**关键限制：当前 `/camera/depth/image_raw` 不是绕过 OpenNI 配准的“配准前原生深度”。** 配准在 `readFrame()` 之前已经由 OpenNI 分支处理；两路 ROS 输出只是同一帧的整数与米制浮点表示。两路 stamp 相等能够验证 SDK 的派生发布，不能测量真正硬件配准前后之间的时间差。本次没有改变 `depth_registration`，没有取得同一物理帧的未配准/已配准原始对照。

此外，launch 叫“hardware registration”不证明计算全部位于 ASIC：S11 `RegistrationType` 的默认策略可由厂商库选择硬件或软件。本次确认的是 OpenNI 的深度到彩色配准开关及 ROS 分支；实际硬件加速/库内软件的选择暂时未知。

### 6.2 RGB 与 Depth 矫正

**[源码确认]** S18 对零畸变直接发布输入图；否则利用 `image_geometry` 进行重映射，再以输入的 `header` 构造输出图。两条路径都保留输入 stamp，没有重新调用 `ros::Time::now()`。

本机 RGB CameraInfo 的 `D=[0,0,0,0,1e-10]`，来自 S1 所在文件 `:473–474` 的硬编码值；R 也非单位阵。因此本机 RGB 确实执行了像素重映射，不能仅因畸变值很小就认定数据完全透传。保存的三帧经过与 image_geometry 一致的 **CV_16SC2 + INTER_LINEAR** 重建，与实际矫正图 SHA-256 精确相同。

S20 的米制转换也复制 Header。处理需要时间，影响发布/接收时刻；这些节点不会用处理完成时刻重写图像时间。

### 6.3 系统软件配准分支

**[源码确认，当前未运行此分支]** 对安装版本 1.17.0，S19 `:168–169` 明确使用 **Depth 图 stamp** 和 **RGB CameraInfo frame_id**；`:191–193` 给配准 CameraInfo 使用同样的 Depth stamp。

它没有整体复制 Depth Header，而是分别设置 stamp/frame_id；不能宣称软件配准“完整继承原始 Header”。这个安装版本也没有用 RGB stamp 替换 Depth stamp 的参数分支，不能套用其他版本 `use_rgb_timestamp` 的行为。算法做空间重投影，使用 RGB 的相机模型/坐标系，不等于把深度数据改为 RGB 的采集时刻，也不提供动态场景的时间去畸变。

### 6.4 时间与 Header 对照

| 环节 | stamp | frame_id / Header | 是否调用 now 重打戳 |
|---|---|---|---|
| UVC RGB 原始发布 | 回调时间回退结果 | SDK 设置 RGB optical frame，Image/CameraInfo stamp 相同 | 回调入口调用一次 |
| RGB 矫正 | 与该帧 RGB raw 完全一致 | 源码透传或复制整个 Header | 否 |
| OpenNI Depth 开启配准后的发布 | Depth 映射时间减固定偏移 | SDK 设置为 RGB optical frame | 否，沿用 listener 时间 |
| 本机 Depth 整数→浮点派生 | 与整数图完全一致 | `new_image->header=raw_image->header` | 否 |
| 本机配准 Depth 再矫正 | 与输入 Depth 完全一致 | 透传或复制 Header | 否 |
| `depth_image_proc/register` 软件分支 | Depth stamp | 新建 Header，只明确设 stamp 与 RGB frame_id | 否 |

**[源码确认]** “源码复制 Header”与“跨 ROS publisher 的 wire-level `header.seq` 一定相同”是两个不同命题。与本机 roscpp 对应的 `/home/korey/my_work/astra_timestamp_audit_20261129_084509/external/roscpp_1.17.4_publication.cpp:189–200` 在传输前递增各 publisher 的计数并重写 `header.seq`，不改 stamp。本次没有把不同话题的 seq 相等作为配对前提；seq 仅作为观察值和单话题缺消息诊断。图像 frame_id 表示空间坐标系，不能用它判断时间来源。

## 7. 硬件识别与曝光控制

### 7.1 `/dev/video0` 实际不是这台 Astra 的 RGB

**[实验确认]** 本机按 udev/sysfs USB VID/PID 识别：

| 接口 | 实际设备 |
|---|---|
| `/dev/video0`、`video1` | HP 后置摄像头，VID:PID `05c8:03b6` |
| `/dev/video4`、`video5` | Astra RGB UVC 接口，VID:PID `2bc5:050f`，Sonix，序列 `SN0001`；video5 为配套元数据接口 |
| USB `2bc5:060f` | Orbbec 深度接口，厂商自定义 Bulk 输入端点 0x81/0x82；不作为普通 V4L2 Depth 视频节点 |

`lsusb` 简短设备名把 `2bc5:050f` 显示为 USB2.0 Hub；详细描述符及 sysfs 证实它实际为 Video 类接口。因此本次未按简短名称误判设备。

用户提供的 `min=2 max=1250 default=156`，本次在 **HP `/dev/video0` 原样复现**。本机 Astra `/dev/video4` 实际为 `min=1 max=5000 default=157`。设备编号可能在别的开机环境变化；上述判定只针对本机本次 VID/PID 对应关系。

### 7.2 手动曝光机制与单位

**[源码确认、接口实验确认；未执行手动设置]**

| 接口 | 手动/自动编码 | 曝光值单位 |
|---|---|---|
| V4L2 `exposure_auto` | 1 手动；3 Aperture Priority 自动曝光，本机支持这些菜单项 | `exposure_absolute` 每格 100 µs |
| `UVCCamera.cfg.auto_exposure` | 0 手动、3 Aperture Priority；代码用 `1 << value` 转换 | cfg `exposure_absolute` 为秒，代码乘 10000 |
| libuvc `uvc_set_ae_mode` | 1 手动；8 Aperture Priority | `uvc_set_exposure_abs` 原始单位为 100 µs |
| SDK `set_uvc_exposure` | 请求 0 切自动；非零先设手动，再设曝光 | 原始 100 µs 单位；代码拒绝大于 330，即 33 ms |
| SDK `get_uvc_exposure` | UVC GET_CUR | 返回原始单位，没有逐帧曝光开始/结束信息 |

例如原始值 156 表示名义 15.6 ms，157 表示 15.7 ms；不表示 156/157 微秒或毫秒。曝光单位依据 [Linux 内核 V4L2 控制文档](https://www.kernel.org/doc/html/v4.20/media/uapi/v4l/extended-controls.html#camera-control-reference)。自动曝光状态下该控件标记 inactive，不能把读出的存储值直接当成每一帧的真实积分时长。

S3 服务的非零请求会在检查 `>330` 之前先切到手动，这是另一个接口副作用；本次未调用该服务。

### 7.3 SDK 会不会覆盖 V4L2 设置：现场观察

**[源码确认、实验确认]** SDK 通过 libusb/UVC 控制同一个物理摄像头，V4L2 与 libuvc 不是两套独立硬件参数。S2 的动态配置回调会调用 `uvc_set_ae_mode`、`uvc_set_ae_priority`、`uvc_set_exposure_abs` 等。

| Astra RGB 控件 | 本次开流前只读值 | 采样后只读值 |
|---|---:|---:|
| exposure_auto | 3 | 3 |
| exposure_absolute（inactive） | 157 | 1 |
| exposure_auto_priority | 1 | 0 |

采样期间只读 `get_uvc_exposure` 也返回 1。这证明 SDK 的自动配置可能覆盖事先通过 V4L2 设定的存储值；**不证明当前 AE 帧真实曝光为 0.1 ms**。实际动态配置 `exposure_absolute=0.0001`、`auto_exposure=3` 与代码转换路径相符。

采样前后 `/camera/astraplus` 另有以下驱动自行回写：`focus_absolute:0→32764`、`scanning_mode:0→864`、`pan_absolute:0→687442984`、`tilt_absolute:0→32617`、`iris_absolute:0→6.9525711676822e-310`。时间相关参数及 offsets 未变。

**[源码确认、合理推断]** `/home/korey/my_work/ROS_SDK/ros_astra_camera/include/libuvc_camera/camera_driver.h:103–105` 声明的 `config_` 没有在构造函数中初始化为默认配置。生成的配置类包含未初始化的基础类型；S2 `:317–322` 在设置失败后把旧 `config_` 值回填 `new_config`。日志中可见相应不支持控件设置失败。异常参数与这个未初始化/失败回填路径一致；没有逐条插桩证实所有异常值来源，故根因标为合理推断。本次没有修复或恢复这些参数。

这也是后续“保持现场参数不动”时必须避免由首个订阅触发重新开流的原因。

### 7.4 能力判定

| 能力 | 结论 | 证据等级 |
|---|---|---|
| RGB 手动曝光接口 | 有 V4L2/UVC/ROS 服务机制；实际范围已只读查询，写入效果本次未验证 | 源码确认、实验确认 |
| 每帧真实曝光开始/结束时刻 | 当前 SDK 没有提供；曝光长度控件不能补足绝对时刻 | 源码确认；硬件事件未知 |
| RGB 有效设备采集时间戳 | 当前 ROS 输出没有；UVC payload 是否有可利用计数未知 | 源码确认、暂时未知 |
| Depth 设备计数 | 库支持固件计数路径，默认配置指向该路径；锁存事件未知 | 二进制/配置确认、合理推断 |
| 硬件触发 | 本 SDK 没有 Astra Pro Plus 的外部触发调用链；厂商 Astra Series 规格列 Trigger 为 N/A | 源码与官方资料确认 |
| PTP | 本 SDK 的相机路径没有 PTP 实现；USB 设备描述符没有提供相应网络授时接口；未公开硬件能力未知 | 源码确认、暂时未知 |
| 全局/滚动快门 | 未找到该实物传感器型号和精确 Pro Plus 快门规格的可靠证据，保留未知 | 暂时未知 |

厂商型号页包括 Astra Pro Plus，并标明触发能力为 N/A，见 [Orbbec Astra Series 规格](https://www.orbbec.com/products/structured-light-camera/astra-series/)。旧 Astra/Astra Pro 的论坛答复不能直接用来确定 Pro Plus RGB 或 IR 的快门类型；“progressive”“MJPEG”或 Sonix USB 控制芯片型号也不能证明全局快门。

## 8. 本次运行时验证与统计

### 8.1 方法、窗口与证据保存

**[实验确认]** 相机由用户启动后，本次采样程序只订阅原始 `sensor_msgs/Image`、CameraInfo、Livox 预期话题与 rosout。每次回调第一时间分别记录：

```text
header.stamp 的整数纳秒
本机 rospy.Time.now() 的整数纳秒
time.time_ns() 与 time.monotonic_ns()
header.seq/frame_id、图像格式与 SHA-256
Depth 转换后用于核验的规范化载荷摘要
```

采样目标为 120 秒，开始时间 **08:47:18.696970**，最后消息接收约 **08:49:18.929341**，含订阅退出的程序总时长 121.043 秒。数据使用新建 JSONL 记录，不需要额外 rosbag；既有 bag、记录及分析目录均未覆盖。

运行时全量数据、脚本、进程映射、配置前后快照、外部源码、源文件快照和摘要保存于：

`/home/korey/my_work/astra_timestamp_audit_20261129_084509/`

`runtime_samples.jsonl` SHA-256：

```text
65e8c8bc178d37e76984fb582090cac95ca4ec5d84809d9e554d697f806cab42
```

目录的 `SHA256SUMS.json` 给出全部证据文件摘要。主统计来自 `runtime_statistics.json`，继承核验来自 `inheritance_statistics.json`，独立 RGB 像素核验来自 `rgb_payload_offline_verified.json`。另有一次使用 CV_32FC1 的探索性像素重建没有精确匹配，原因是映射量化与系统 CV_16SC2 不同；最终结论采用同系统实现的 CV_16SC2 重建结果，见证据 README，不能将探索性零匹配结果理解为源帧不一致。

### 8.2 频率、时间间隔与消息年龄

下表稳态统计去掉每个话题最初 5 秒；全量计数保留启动阶段。Hz 按订阅回调的 monotonic 时间跨度计算。年龄定义为 `接收回调 ROS now - header.stamp`，单位 ms；不是从曝光起算的物理延迟。

| 话题（简称） | 全量/稳态帧数 | 稳态 Hz | header间隔中位/P99 ms | 年龄中位/P95/P99/最大 ms |
|---|---:|---:|---|---|
| RGB raw | 3575 / 3424 | 30.00343 | 32.071760 / 36.328189 | 6.196 / 13.028 / 21.148 / 77.322 |
| RGB rect | 3575 / 3424 | 30.00547 | 32.071760 / 36.328189 | 12.437 / 21.360 / 32.437 / 68.771 |
| Depth raw | 3600 / 3450 | 29.99451 | 33.337831 / 33.698283 | 35.878 / 49.298 / 177.005 / 393.376 |
| Depth 浮点派生 | 3599 / 3449 | 29.98438 | 33.337831 / 33.703513 | 42.815 / 54.777 / 188.043 / 369.229 |
| Depth 派生后矫正 | 3600 / 3449 | 29.99313 | 33.337831 / 33.698323 | 45.954 / 54.468 / 84.003 / 196.029 |
| IR | 3601 / 3451 | 29.99431 | 33.337832 / 33.404954 | 35.895 / 40.691 / 50.221 / 126.132 |

**[实验确认]** 原始 RGB header 间隔均值 33.329534 ms、标准差 1.897336 ms，P95 36.110799 ms，最大 41.207206 ms；明显不是每帧严格等间隔的设备曝光计数。稳态原始 Depth 间隔标准差 0.108802 ms，IR 为 0.033613 ms；这只说明数值序列更平滑，不证明它们的绝对采集时刻正确。

Depth 派生浮点图少收到 1 条消息，单话题 seq 出现 1 次向前跳号，最大 header 间隔 66.220045 ms；原始 Depth 没有对应间隔异常，故不能直接归为相机设备丢帧。可能涉及 publisher 队列或订阅/传输链，具体位置未定位。

### 8.3 真实 stamp 与接收时刻示例

下列来自各自话题首条记录，**不是三路同一物理采样事件**：

| 话题 | header.stamp（秒.纳秒） | 接收回调 ROS 时间（秒.纳秒） |
|---|---|---|
| RGB raw | 1795913239.731192815 | 1795913239.752230405 |
| Depth raw | 1795913238.850939981 | 1795913238.886803150 |
| IR | 1795913238.839978449 | 1795913238.876226186 |

RGB 启动比 Depth/IR 的首条消息晚，是订阅触发开流与初始化的实际过程；不能按三路的“第一帧”互相计算物理同步误差。

### 8.4 矫正与派生输出的对比

配对先由第 6 节证明代码继承关系，再检查各源流的唯一 stamp 集合及输出覆盖；没有用 rosbag 记录时刻配对，也没有假设不同节点 seq 相同。RGB 另外对保存的三张 raw 图按实际 K/D/R/P 独立重建矫正图，以 SHA-256 在输出里寻找相同载荷，**该独立配对不使用 stamp/seq 作为键**。

| 验证对象 | 两路数量 | 已核验共有帧数 | stamp 差值 | 未覆盖情况 |
|---|---:|---:|---|---|
| RGB raw → rect | 3575 / 3575 | 3575 | 0 ns | 无；其中 3 对另经独立像素重建匹配 |
| Depth raw → registered/raw | 3600 / 3599 | 3599 | 0 ns | raw 有 1 条未在派生订阅中收到 |
| registered/raw → hw_registered/rect | 3599 / 3600 | 3599 | 0 ns | rect 多收到与上项缺失位置对应的 1 条 |

三对独立 RGB 内容匹配示例的 stamp（raw 与 rect 相同）：

```text
1795913239.731192815
1795913239.763277979
1795913239.798994705
```

**[实验确认、限制]** Depth raw 3600 帧 SHA-256 全部相同，且与全零 640×480 16UC1 载荷一致；派生浮点图全部无有效像素。因此不能靠 Depth 像素唯一匹配帧；表中 Depth 是在源码已证明同帧派生前提下的 stamp 集合核验，不是独立内容识别，也不是对“硬件配准前后”的帧匹配实测。

相同 stamp 的消息在接收回调层的相对时间如下：

| 输出减输入的订阅接收时间 | 中位 ms | P95 ms | 最小 / 最大 ms |
|---|---:|---:|---|
| RGB rect − raw | 5.371 | 11.758 | -31.825 / 52.687 |
| Depth 浮点派生 − raw | 6.287 | 12.428 | -83.362 / 88.874 |
| Depth 派生后矫正 − 浮点派生 | 2.816 | 6.021 | -253.306 / 39.373 |

负值表明不同 TCPROS 连接、订阅线程/缓冲及调度可能使派生图的订阅回调先执行，**不是负的算法处理耗时**。这些数值不能当成 image_proc 函数的 CPU 时间或精确 publish-to-publish 延迟；能够确认的是处理没有重写 stamp。

### 8.5 RGB 与 Depth 时间差

本机没有已经证明的跨传感器曝光对应关系，所以不能把“最近的两条消息”称为同步帧。本次仅给出两种诊断性邻近统计，稳态 RGB 为基准，且去掉对照流覆盖边界以外的消息：

| 邻近选择依据 | 样本数 | RGB stamp − Depth stamp：最小 / 中位 / P95 / 最大 ms | RGB 接收 − Depth 接收：中位 ms |
|---|---:|---|---:|
| header.stamp 最近邻 | 3423 | -16.718 / -1.076 / 14.926 / 16.888 | -32.482 |
| 订阅接收 monotonic 最近邻 | 3424 | 2.014 / 29.990 / 46.022 / 391.202 | -2.226 |

按 header 最近邻会自然把约一帧的偏差折回半帧范围，容易掩盖整帧延迟；按接收时刻最近邻又受 USB、队列和调度影响。这两个表**都不是 RGB—Depth 的真实曝光时间误差，也不能用来确定应该加减多少 offset**。同时间段接收的 RGB 比 Depth 数值上约晚 30 ms，与 Depth 独有 -33 ms 的实现相容，但不能由此确认其物理补偿正确。

### 8.6 跳变、重复、漂移与量化

**[实验确认]**

- 所有采样图像流：零 stamp 0 次，倒退 0 次，相邻重复 stamp 0 次。主要原始流未见大于 50 ms 的 header 间隔；Depth 浮点派生流因少 1 条有一次约 66 ms 间隔。
- RGB raw 稳态消息年龄最大 77.322 ms；Depth raw 最大 393.376 ms，浮点派生最大 369.229 ms。消息年龄尾部包含本次多话题采样的负载影响，不能当作相机硬件极限。
- Depth/IR 的 `(stamp + 33ms)` 均落在 epoch double 时间的约 **238.418579 ns** 网格附近，整数纳秒取整残差不超过 0.5 ns；与 S5 使用 `double` 加法、`fromSec` 的实现一致。这不是设备具有纳秒采集精度的证据。整数差值 GCD 为 1 ns，也不能据此排除该量化。
- RGB 纳秒部分没有被压到每秒开头 1 ms 范围，符合回退路径；本次没有观察到潜在微秒误用分支的量化表现。

**[合理推断、暂时未知]** 两路相对相位有滑动迹象：RGB 与 Depth 全量平均 header 周期约相差 9.926 µs，最近邻差值覆盖接近完整的半帧范围。但 RGB 是主机回调戳，Depth 是独立中值映射；这不能作为两个传感器晶振漂移的 ppm 标定。稳态“年龄随时间”的拟合斜率约 RGB -0.0318 ms/s、Depth +0.0279 ms/s、IR +0.00169 ms/s，混合了接收排队变化，也不能解释成硬件时钟漂移。需要原始设备计数与更长、带物理对照的实验。

### 8.7 有效图像、雷达与 IMU 的验证边界

**[实验确认]** Depth 所有采样载荷全零；未调整激光、曝光、配准、IR 使能或分辨率去排查，因此无效深度的具体原因未知。不能据此把全部原因归给时间戳代码。

Livox 进程在，但 Master 的 publisher 列表没有 `/livox/lidar`、`/livox/imu`，120 秒内均收到 0 条。网络只读检查显示预期有线接口 `eno1 DOWN`，且没有本机配置所需的 `192.168.1.5` 地址；这与无雷达流一致，但本次没有修网络或改变驱动配置。

因此 **RGB/Depth/IR 与 MID-360S 点云、IMU 的时间差、IMU 抖动、PTP 锁定及 FAST-LIO2/RTAB-Map/FAST-LIVO2 运行效果，都没有本次联合实验结果**。已有其他日期 bag/分析目录仅用于发现历史线索，没有冒充本次设备实测数据。

## 9. 时间戳来源及单位对照总表

| 字段/阶段 | 来源 | 原始单位 | 转到 ROS 的方式 | 物理事件意义 | 确认程度 |
|---|---|---|---|---|---|
| RGB UVC PTS | payload 可选设备计数 | 设备 tick；描述符声明时钟 15 MHz | 当前未用于 ROS 时间映射 | 设备是否发有效值、锁存事件未知 | 解析源码确认，实物有效性未知 |
| RGB UVC SCR/STC | payload 可选设备计数 | 设备 tick，另有 SOF 部分 | 当前只保存私有值 | 未建立与曝光/主机对应 | 同上 |
| `frame.capture_time` | 流结构清零后未填 | timeval：秒+微秒 | 当前 `{0,0}` 导致回退 | 没有有效采集事件 | 源码、二进制确认 |
| RGB `header.stamp` | Ubuntu 主机 ROS 当前时间 | 秒+纳秒 | 回调入口 `now()` | 完整组帧后的用户回调附近 | 源码、实验确认 |
| OpenNI OniFrame timestamp | 默认固件计数路径，另有 Host 分支 | API 微秒 | 库内计数展开/频率转换 | 固件锁存事件未知 | API/二进制确认，实际来源推断 |
| IR 特殊回退 | Depth 不工作等条件下主机相对计数 | 微秒 | 仍由同一个 API 返回 | 主机事件，不保证设备事件 | 二进制分支确认，本次选路未知 |
| Depth/IR listener stamp | OpenNI 秒+最近 15 帧偏移中值，或 ROS now | 浮点秒 | `fromSec` | 带主机到达偏差的 ROS 轴映射 | 源码确认 |
| `*_time_offset` | ROS 配置 | 秒 | 加 ROS Duration | 人为数值平移，无新增测量信息 | 源码、配置确认 |
| RGB rect stamp | 输入 RGB Header | ROS 秒+纳秒 | 复制/透传 | 沿用源帧意义 | 源码、实验确认 |
| 当前 registered Depth stamp | 同一 Depth 输入帧 | ROS 秒+纳秒 | 转浮点/矫正时继承 | 仍是 Depth 时间 | 源码、实验确认 |
| 本次接收时间 | 审计订阅进程 | ROS 纳秒、wall ns、monotonic ns | 回调开始读取 | 订阅者收到并调度到回调的时刻 | 实验确认 |

## 10. 问题、标定需求与建图适用性

### 10.1 发现的问题与影响

| 项目 | 影响 | 等级/当前情况 |
|---|---|---|
| RGB 微秒直接作为纳秒 | 若换用能填写 capture_time 的库，将产生随秒内位置变化的严重误差 | 源码确认；当前被回退掩盖，尚未修复 |
| RGB 依赖主机回调戳 | 无法剔除曝光至完整组帧的变化时延 | 源码确认 |
| `timestamp_method` 只有配置没有选择逻辑 | 参数/注释误导使用者以为是 frame start | 源码确认 |
| -33 ms 缺少型号与帧率标定依据 | 无法据默认值保证 RGB/Depth/IR 绝对时刻一致 | 依据未知 |
| UVC RGB 不应用 color offset | 三个参数看似对称，实际路径不对称 | 源码确认 |
| Depth/IR 分别做中值映射 | 会把流间不同延迟写入各自映射；动态配置还会清滤波器 | 源码确认 |
| 没有统一设备—主机—雷达时钟模型 | 主机时间同域不代表物理采集同步，长期误差没有验收 | 源码确认、实验缺项 |
| 开流配置及未初始化旧配置 | 读取式订阅也可能间接改变设置、回填异常动态参数 | 实验确认、根因合理推断 |
| Depth 全零、Livox 无消息 | 当前不能完成有效 RGB-D 与 LiDAR/IMU 联合建图 | 实验确认 |
| RGB CameraInfo 使用近零硬编码 D | rect 输出名称不等于镜头真实畸变已完整标定 | 源码确认；几何精度未验收 |

### 10.2 是否需要修改 SDK

**[工程判断，未实施修改]** 若目标是可靠的多传感器采集时刻对齐，**需要修改或替换时间戳/驱动方案**。最明确的代码问题是时间单位、无效参数语义、初始化及开流配置副作用；它们可以在独立小补丁中修正，但修正单位并不能凭空产生硬件曝光时间。

如果只先做低速、宽容差的 ROS 数据接入，可以保持当前驱动继续进行后续有界验证；不能因为普通 SLAM 消费程序能运行，就把本 SDK 标为满足严格同步。是否必须改底层 libuvc，要先看实机 PTS/SCR 是否有效以及锁存意义是否可识别；没有有效设备计数时，仅在回调上套一个时间偏移不能达到同样效果。

### 10.3 是否需要额外时间偏移标定

**[工程判断] 需要。** 至少要区分并估计：RGB 参考采样时刻与 IMU 的偏差、Depth/IR 与 RGB 的偏差、雷达与其 IMU 在当前授时模式下的时间关系，以及不同流主机映射带来的相对偏移。

物理标定应使用已知事件或共同运动，不能靠话题最邻近、接收时间或者 seq 对齐。RGB/IMU 可用足够动态的旋转运动估计时间偏差；同时验证重复运行、曝光变化、帧率变化和 CPU/USB 负载变化下偏差是否稳定。若确为滚动快门，还需要测量读出时间/参考行，单一常数偏移无法描述整幅图像所有像素的采样时刻。

固定偏移应只在一个明确层应用。先写出符号约定，例如 `t_corrected=t_published+delta`，再记录 SDK、数据转换、RTAB-Map、FAST-LIVO2 各层已经加减的项。本次没有改任何 offset 去“对齐”样本。

### 10.4 FAST-LIO2 + RTAB-Map

**[工程判断]** FAST-LIO2 的核心输入是 LiDAR 与 IMU，相机时间不直接决定纯 LIO 能否运行。但本地 Livox 驱动自身也必须核对：

- `/home/korey/my_work/ROS_SDK/livox_ros_driver2/src/comm/pub_handler.cpp:265–274`：PTP/GPS 模式采用包时间；无同步模式回退到主机 `high_resolution_clock::now()`。
- 同文件 `:111–125` 将该时间交给 IMU；`/home/korey/my_work/ROS_SDK/livox_ros_driver2/src/lddc.cpp:312–316,482–487` 再生成 ROS stamp。
- 本机 `xfer_format=0`，即 PointCloud2。还需核对实际 FAST-LIO2 的订阅类型、MID-360S 适配与每点时间字段；本次没有运行算法，不能认定已匹配。

这说明“雷达内置 IMU”或“同时启动”不足以证明输出已按同一个设备时钟对齐。FAST-LIO 官方也把软件同步视为有限保障，见 [FAST_LIO 项目说明](https://github.com/hku-mars/FAST_LIO)。

RTAB-Map 可以在适当配置的近似同步、外部 odometry/TF 与 RGB-D 数据上工作；但近似同步只选择数值时间相近的消息，不修复物理采样时差。当前 Depth 无效、雷达无流，所以**本次现场状态不满足有效 FAST-LIO2 + RTAB-Map 建图验收**。排除这些运行障碍并完成时空标定后，可作为低速建图候选方案，实际可接受程度需要动态场景和闭环结果验证。

### 10.5 FAST-LIVO2

**[工程判断]** 当前还缺少可靠的视觉—惯性采样时间基础，不能直接认定可稳定运行 FAST-LIVO2。官方仓库提供硬同步设备方案，见 [FAST-LIVO2](https://github.com/hku-mars/FAST-LIVO2)。本次核查的上游 `LIVMapper.cpp:72–74,776,847,953,1047` 读取时间偏移参数，图像时间由输入 stamp 加 `img_time_offset`，同步计算还使用 `exposure_time_init`；这些参数不是对任意 USB 延迟和未知快门模型的自动恢复。

不把硬同步视为所有实验的绝对先决条件，但至少要有经过验证、可重复、误差足够小的采样时刻估计，以及 LiDAR/IMU 的稳定公共时基。当前回调戳、未解释 -33 ms、未知快门与无联合数据无法提供该保证。

可按运动与像素误差预算设验收标准，而不是泛化一个官方不存在的统一毫秒阈值。例如小角度近似 `pixel_error ≈ f_px × |omega| × |delta_t|`：本机 f 约 545 px，角速度 1 rad/s 时，33 ms 约为 18 px；若容许 1 px，则时间误差需约 1.8 ms 以内。这个例子是工程预算，不是 FAST-LIVO2 官方硬阈值，也没有证明本机已经达到。

## 11. 下一步最小化修改与验证方案（仅方案，等待确认）

本次到此只提交分析和证据，**下面所有修改、额外开流/参数试验及权限变更均未执行**。

### 11.1 先补全不依赖源码修改的现场条件

1. 用户确认深度场景、设备供电/连接及雷达网络；在保持已确认参数的持续既有采集流上先获得有效 Depth 和 LiDAR/IMU。分别验收有效像素率、实际话题和驱动状态，不把无效帧的稳定时间当成采集成功。
2. 保存 VID/PID、序列号、固件/库摘要、所有已生效参数及真实 V4L2 控件。需要严格无副作用时，保持既有订阅者持续存在，避免首个订阅/最后一个订阅触发 SDK 开关流。
3. 从同一个记录进程记录整数 stamp、主机 realtime/monotonic 接收时间、原始图像与 LiDAR/IMU。必要时新建唯一文件名 rosbag，禁止覆盖；记录接收时刻只用于延迟诊断。
4. 做至少数分钟至十几分钟、有动态运动及已知事件的联合采样，再检查短时抖动、长期漂移、时钟跳变、曝光变化和负载依赖。本次约两分钟不能覆盖长周期重置或所有计数回绕。

### 11.2 最小诊断补丁：先记录来源，不改变时间策略

**RGB 诊断（独立分支/独立构建）：** 在 S1 回调入口增加只读诊断记录：`frame.sequence`、原始 `capture_time.sec/usec`、主机 realtime/monotonic、最终 stamp 和是否回退。对本机零字段结论可直接复核，不改变现有输出。

**libuvc 诊断：** 如被允许使用 usbmon，可先做被动 USB payload 捕获；当前接口不可读，额外权限/模块需要单独确认。否则在独立 libuvc 构建的 payload 解析处记录 flags、原始 PTS、SCR/STC 与 SOF 字段、主机包到达时刻、frame sequence，低频或二进制缓冲记录以降低扰动。只让诊断驱动加载该独立库，保留现有系统库。验证计数非零/单调、重复模式、回绕、与帧间隔及描述符时钟的对应关系后，才讨论设备到主机的时钟映射。

**Depth/IR 诊断：** 在 S5 中记录 stream 类型、OpenNI frameIndex、`getTimestamp()` 原值、`ros_now`、原始 time_diff、中值、固定 offset、最终 stamp；只读查询 `XN_MODULE_PROPERTY_HOST_TIMESTAMPS`，必要时记录 IR 所用底层分支。这样才能区分底层时间来源、ROS 映射和固定偏移。不要先切换 `use_device_time` 或修改三个 offsets 来掩盖问题。

若底层字段确实对应一个设备计数，先在独立数据中评估 `host=a*device+b` 的频率比和稳定性，并区分主机接收延迟偏置与曝光参考事件。映射拟合成功不等于已经标定曝光开始。

### 11.3 经确认后分开提交的最小功能修正

| 独立事项 | 最小修改范围 | 验证目标 |
|---|---|---|
| RGB 单位修正 | S1 构造 ROS 时间前转换微秒到纳秒，并检查合法范围 | 人工非零 timeval 的秒内误差消失；零值仍正常回退 |
| 配置初始化/失败回填 | 初始化 `config_` 为生成默认值或可靠初始配置；不支持控件避免无意义写入 | 不再回写未初始化数值；启动/订阅前后参数行为可解释 |
| 时间语义显式化 | 为实际支持的时间来源实现选择；不可提供的 start/stop 明确报告不可用 | 参数描述与实际 stamp 来源一致，不静默伪称曝光时间 |
| 时基与偏移统一 | 根据有效计数及实测延迟设计一次性映射/偏移层，保留原始时刻诊断 | 各层总偏移有明确符号，避免重复补偿 |

不要把“乘 1000”“统一减 33 ms”“把处理后时间改成 now”打包当作同步修复。前者仅修单位；后两者不能恢复未知采集事件。

### 11.4 物理标定和最终验收

先确定 RGB/IR 快门类型和参考行；使用可辨识的时序光源/共同运动取得采集事件基准，或向厂商确认 PTS/固件时间锁存定义。完成相机—IMU 时间偏移与空间外参标定，核实雷达/IMU 的包时间类型及公共授时状态。然后在静态、平移、旋转和不同负载下重复运行 FAST-LIO2 + RTAB-Map，再对 FAST-LIVO2 观察重投影误差、跟踪稳定性和地图一致性。

如果实机没有可验证的采集计数或触发能力，而观测误差不能满足目标动态场景预算，应考虑提供已知快门/采集时间与可验证硬同步的相机；本次不提出未经实测的具体替换型号。

## 12. 未知项、复核命令与交付完整性

### 12.1 仍需实验/厂商资料补足的事实

| 未知项 | 为什么本次不能确认 |
|---|---|
| Astra 实际 payload 的 PTS/SCR 有效性 | 没有 USB payload 读权限或已批准的 libuvc 诊断构建 |
| RGB/Depth/IR 时间的曝光起止含义 | 缺少精确硬件/固件锁存定义与物理事件对照 |
| Pro Plus RGB、IR 的快门类型/读出时间 | 未取得对应实物传感器的准确资料 |
| 实机 PTP/未公开触发扩展 | 当前 SDK 无实现；公开产品触发规格 N/A，不假定隐藏扩展 |
| 本次 IR 特殊回退分支是否选中 | 没有原始 OpenNI 时间和私有流状态记录 |
| OpenNI 内部配准到底在 ASIC 还是主机库 | 配准模式开启不等于硬件加速选路得到验证 |
| 同一帧硬件配准前后的真正时间差 | 当前 ROS 两路已处于同一 OpenNI 输出之后 |
| -33 ms 的历史物理依据 | 源码/初始提交无解释，也未找到厂商标定数据 |
| 真实 RGB—Depth—LiDAR—IMU 偏移与漂移 | 无已证明曝光对应关系；本次 LiDAR/IMU 没有消息 |
| Depth 全零原因及完整建图效果 | 按本次不改参数约束没有进一步设置实验，也未运行建图程序 |

### 12.2 可重复的只读复核入口

以下只用于查询；不包含启动或设置命令。普通话题订阅会触发当前 SDK 懒启动，重复采样前应先确认持续既有采集状态。

```bash
cd /home/korey/my_work/ROS_SDK
git status --short
rospack find astra_camera
rosnode list
rostopic list -v
rosparam get /camera/driver
rosparam get /camera/astraplus
rosservice call /camera/camera_nodelet_manager/list '{}'
lsusb -v -d 2bc5:050f
lsusb -v -d 2bc5:060f
v4l2-ctl -d /dev/video4 --list-ctrls-menus
dpkg-query -W libuvc0 libuvc-dev ros-noetic-image-proc ros-noetic-depth-image-proc
```

动态 PID 需要从 ROS 查询后核对 `/proc/<pid>/maps`，不要固定使用本报告的 PID。重启后先按 VID/PID 确定 V4L2 节点，也不要固定假设仍是 video4。

### 12.3 交付与未修改证明

本报告是 SDK 目录内唯一由本任务新增的交付文件：

`/home/korey/my_work/ROS_SDK/ASTRA_TIMESTAMP_ANALYSIS.md`

工作开始时已有 `script/bag2pcd.py` 的用户修改及 `script/bag2pcd.py.bak` 未跟踪文件，均未触碰。对 539 项既有跟踪文件及相机/bringup 源码配置建立 SHA-256 基线，完成时再次校验未改变。最终检查还发现工作期间由其他操作新增的未跟踪 `start_ptp.sh`，本任务没有创建、执行或修改它，保留原样；因此不能将整个工作区的新增文件全部归于本任务。系统授时及节点数据结论仅描述本次相应快照与采样窗口，不代表后续并发调整后的状态。完整证据单独新增在 `/home/korey/my_work/astra_timestamp_audit_20261129_084509`，没有覆盖原有 `timing_analysis`、rosbag 或验证记录。

本次没有修复任何发现的问题，没有提交代码、替换运行程序或修改时间偏移。后续修改以第 11 节的具体方案为边界，等待进一步确认。
