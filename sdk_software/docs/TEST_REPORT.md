# 测试报告

测试日期：2026-12-02。构建平台 Ubuntu 20.04.6 x86_64，Python 3.8、Qt 5.12/PyQt5 5.14.1、ROS Noetic。

原始证据保存在源码工程 tests/artifacts 与 build 日志，未将模拟结果当作真实硬件通过。下面均为实际执行结果。

## 结果

| 验证项目 | 结果及证据 |
|---|---|
| 隔离编译 Astra、Livox、SDK2 与 C++ 转换节点 | 通过，build/build.log；使用真实 catkin install space |
| Python 核心逻辑 | 7 项通过，build/unit-tests.log：滑动频率、三条有效消息阈值、超时/恢复、无效载荷、配置保存/回退、重复启动、脱离进程组的子进程回收、父进程被强杀后的回收、外部进程保留 |
| C++ 转换单元测试 | 2 项通过，ros_ws/build/test_results/sdk_cloud_converter/gtest-test_sdk_conversion.xml；元数据/XYZ/强度、错误 point_num、空云、NaN 与布局 |
| 模拟 ROS/GUI 集成 | 20 项检查通过，tests/artifacts/simulation.json；实际启动 roscore、合成发布器、转换节点与 RViz |
| 真实驱动管理 | 已连接 Astra Pro Plus 与 MID-360S；真实 RGB、Depth、CustomMsg 和 IMU 持续到达，软件独立连接/断开/重连通过 |
| 真实 RGB-D 预览 | 640×480 双图、32FC1 米制深度、黑色无效像素、鼠标测距、RGB PNG 与原始深度 NPY 保存通过；截图和原始图在 tests/artifacts/hardware-* 与 package/relocation-hardware/ |
| 保留原始雷达数据 | 实际线级消息检查通过：按相同 stamp 匹配源/输出，frame_id、XYZ、intensity、点数、point_step=16 和 row_step 正确；/livox/lidar 保持 CustomMsg |
| RViz | 自动加载 Grid/Axes/Intensity 点云与实际 frame_id；重复测试单实例、关闭 RViz 后转换节点回收、雷达保持发布、再次打开通过 |
| 外部驱动复用 | 使用原 start_sensors.sh 作为 GUI 外的独立 CLI 会话，22 项检查通过；分离、重连、GUI 退出后外部会话与 Master 均保留；tests/artifacts/external-reuse/hardware.json |
| 异常场景 | PointCloud2 直接显示且不启动转换、32FC1、全零深度呈橙色、错误消息类型、Master 不可用均通过；tests/artifacts/scenarios/*.json |
| 无硬件访问 | 在独立 /dev、不开放 USB 的命名空间中实际启动驱动，并使用文档测试网段配置雷达；驱动失败时 GUI 不崩溃，状态与退出清理通过；不冒充物理拔线试验 |
| 数据掉线 | 停止合成发布器后，GUI 自动变为失败；恢复与部分流状态另有核心逻辑测试；未人工拔除真实设备 |
| 自有进程释放 | GUI 退出后自有 driver/converter/RViz/roscore 监督进程表为空；另测普通外部进程不会被误杀 |
| 原 SDK 完整性 | 对开发前的 563 个跟踪文件核对 SHA256，0 个变化；tests/artifacts/original-sdk-integrity.json |
| DEB 内容 | 两个编译驱动、SDK2/OpenNI 库、CustomMsg Python/C++ 生成文件、转换节点、launch/config、图标/desktop、udev、许可证齐备；deb-info/contents 见 tests/artifacts/package |
| 原目录隔离 | 将整个原 ROS_SDK 挂载为空目录，把 DEB 解包内容绑定到最终 /opt/korey-ros-sdk，实际运行 GUI 和真实相机/雷达；23 项检查通过，tests/artifacts/package/relocation-hardware/hardware.json |
| 安装/卸载 | 在可写隔离根目录执行真实 dpkg --force-depends -i 和 dpkg --remove；维护脚本执行成功，入口/desktop 安装及移除正确，用户数据与其他 ROS 标记保留；package/dpkg-lifecycle.log |
| 源码与快捷方式 | Python compileall、shell 语法检查、desktop-file-validate 通过 |

最后一次原目录隔离的真实采样窗口中，实际接收频率约 RGB **29.94 Hz**、Depth **29.82 Hz**、LiDAR **9.98 Hz**、IMU **200.01 Hz**。这是短时间实测，界面持续按单调时钟滑动窗口更新；不是性能保证或物理同步验收。早期测试时 IMU 的 queue_size=1 会在消息集中到达时丢弃样本，已改为 256；图像/点云继续只保留最新帧，界面刷新保持 4 Hz。

## 安装验证的准确边界

隔离根目录中的 dpkg 生命周期测试借用宿主动态库，使用 --force-depends；它验证归档、维护脚本、文件落点和卸载保留行为，**不等于全新系统已安装所有依赖**。另在仅含 Ubuntu focal main/universe、updates/security 和 ROS 官方源的独立 APT 缓存中，使用空 dpkg 状态执行 apt-get -s 安装求解；已成功解析整套依赖。刷新日志和安装求解在 build/apt-verified/。没有修改宿主 APT 源，也没有把本包安装到宿主系统。

ROS focal InRelease 实际下载且通过 Open Robotics 公钥签名验证，官方 ros.asc 的指纹与初始化脚本一致。第一次读取宿主全部源时，无关的 Tailscale 源缺少 Release，造成整体刷新失败；只用本软件所需 Ubuntu/ROS 源的独立刷新已通过。snapshots.ros.org 的 HTTPS 请求在本次网络中出现证书主机名不匹配，未绕过 TLS，也未把快照备用路径记为已验证可用。

最终 DEB 的结构检查、SHA256、依赖与运行代码摘要见 dist/、tests/artifacts/package/。报告文档更新后的最终包再次核对运行文件摘要，确保与上述已执行的运行版本一致。

## 尚未完成

- 没有在另一台全新 Ubuntu 20.04 或完整干净虚拟机上执行依赖下载、安装与卸载；本机空状态依赖求解和命名空间验证不能替代这一步。
- 未人工拔网线/USB、未测试长时间运行、休眠恢复、多相机或多雷达，也未在无既有宽权限规则的干净桌面上实测新 udev ACL。
- 未进行 PTP、物理采集时间同步、内外参标定或任何 SLAM/定位/重建验收。这些不是本软件的算法功能。
- 厂商二进制对外再分发条款仍缺失，见 THIRD_PARTY.md；当前包用于用户已有 SDK 的本地部署验证。

## 深度图步长修复补充验证（2026-12-02）

本机 Noetic 的 Python `CvBridge.imgmsg_to_cv2` 按紧密排列读取像素，未应用 `sensor_msgs/Image.step`。例如宽 1、高 2、步长 4 的 16UC1 帧，实际像素为 0 和 1250 mm、每行另有两个补齐字节，旧实现读成 0 和 0，继而误报没有有效深度。SDK 深度显示与保存现在显式使用行步长和大小端解码，并保存独立的连续像素数组。

- 新增格式回归在旧实现上出现 5 个预期失败；修复后完整 Python 回归 14 项通过，覆盖行补齐、大小端、16 位/浮点深度、独立缓存、无效尺寸/步长/载荷、全零报警及恢复。
- 120 秒独立 ROS Master + 实际 Qt 窗口模拟验证通过：640×480、30Hz RGB/深度、每帧 20000 点的 10Hz CustomMsg 和 200Hz IMU 同时输入。持续检查原始深度像素与有效比例，未出现合法深度被误报无效。
- 注入截断载荷、恢复合法帧、切换全零深度、恢复大端带行补齐的 32FC1，状态与像素检查均通过；保存的 NPY 保留正确像素与本机字节序，退出后自有进程已释放。
- 统一测试入口执行通过：Python 14 项、Catkin 测试汇总 4 项零失败、原有模拟 GUI 的 10 项状态/显示/保存/清理检查均通过。修正保存完成等待后的补充 12 秒输入与恢复检查也通过。
- 结果与日志在 `build/depth-runtime-fix/`，完整模拟输出在 `/tmp/sdk-depth-debug/`。测试使用合成数据，不代表真实 USB/设备的长时间连续运行验收。

用户未保留原始报错，因此不能把所有历史故障归为同一个原因。历史 nodelet core dump 的栈位于 `Loader::unload`、析构与 bond 清理阶段，未作为运行中负载问题的证据；本次没有修改或自动重启相机驱动。此次修复针对已复现的深度帧解析错误。

复现持续输入与恢复检查：

```bash
source /opt/ros/noetic/setup.bash
source ros_ws/install/setup.bash
export PYTHONPATH="$PWD:$PWD/tests:$PYTHONPATH"
QT_QPA_PLATFORM=offscreen python3 tests/integration_depth_runtime.py \
  --output /tmp/sdk-depth-runtime-check --duration 120
```

输出目录须为新目录。该检查自动创建私有 Master 与合成发布器，不连接硬件。

## 复现

```bash
./scripts/build.sh
./scripts/test.sh --rviz
./scripts/test.sh --owned --rviz   # 确认真实设备已由用户释放后
./scripts/build_deb.sh --skip-build
/usr/bin/python3 tests/audit_package.py --hardware
```

最后一项需要 bubblewrap、X11/OpenGL 和已连接的真实设备；模拟可省略 --hardware。测试中仅停止脚本自己创建的任务。原外部会话的首次接管经过用户明确授权，后续外部复用检查使用测试自己创建的 CLI 会话。

## HP60C 集成验证（2026-12-05）

本次增加主界面型号选择，将相邻hp60c_ws的普通ascamera节点接入软件独立install space；沿用已有TF修复、加密配置、图像话题与原始时间戳。没有将10/15Hz实际输出标为30Hz。

- 独立编译与安装通过；HP60C可执行文件和9个厂商共享库安装于`ros_ws/install/lib/ascamera`，配置安装于`share/ascamera/configurationfiles`。厂商库未加入GUI公共库目录，`ldd`无缺失项；复制的CameraPublisher.cpp与hp60c_ws源文件逐字节一致。
- 21项单元/进程回归通过，涵盖旧Astra配置兼容、型号独立设置持久化、HP60C原生话题、请求帧率校验、旧图像/订阅清理、活动连接禁止换型号、外部HP60C节点识别及既有深度格式处理。
- 真实HP60C的26项GUI/ROS检查通过：界面选择与保存、软件自有驱动连接、RGB/Depth持续有效、双图预览、uint16原始深度保留、断开释放、切回Astra话题再切回HP60C、重连、重复连接不创建第二个驱动、外部驱动复用与分离、关闭软件保留外部驱动。测试使用独立Master，结束后测试自身的驱动和Master全部退出。报告：`tests/artifacts/hp60c-final/hardware.json`。
- 实测双640×480，RGB约14.90Hz、Depth约14.90Hz；请求参数30fps，RGB/Depth内参消息持续收到，无数据错误或无效深度报警。未据此认定硬件上限。
- 原有Astra话题模式的完整模拟GUI回归通过，覆盖RGB/Depth、LiDAR/IMU、原始图像保存、失流检测及退出清理；此项不代表重新实测了Astra硬件。报告：`tests/artifacts/hp60c-astra-final/simulation.json`。

复现实机验证（须已释放HP60C）：

```bash
cd /path/to/sdk_software
source /opt/ros/noetic/setup.bash
source ros_ws/install/setup.bash
PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}" /usr/bin/python3 tests/integration_hp60c.py --hardware
```

本次完成源码与install space集成，未重打包或覆盖现有dist下的旧DEB。运行入口为`./scripts/run.sh`。
