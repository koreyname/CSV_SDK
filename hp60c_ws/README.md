# HP60C ROS1 Noetic 工作区

源SDK：`/home/korey/Downloads/EaiCameraSdk_v1.2.28.20241015`。
该目录保留未修复状态；本工作区迁移了普通节点`ascamera`、nodelet包`ascamera_nodelet`（目录`src/as_nodelet`）及其原厂库、头文件、配置和辅助脚本。未复制旧build/devel；未接入父仓库的Astra/MID360S联合启动。

## 备份

修改前的完整SDK备份（含当前已解包内容、原始.pkg和已有构建产物）：

```text
/home/korey/Downloads/hp60c_sdk_backups/EaiCameraSdk_v1.2.28.20241015_unmodified_20261203_153248.tar.gz
SHA256: 627390366395fea3856412d747d8c459ddf8a9bbd2c06c7336daf00dda520a27
```

同目录的`.manifest.json`记录源文件哈希/符号链接，`.sha256`记录压缩包校验值。归档创建后已逐文件校验。迁移来源记录另见[validation/vendor_baseline.json](validation/vendor_baseline.json)。恢复时应解到新目录，避免覆盖已有工作。

## 本次修复

普通node和nodelet原先在D2C开启时向同一个`camera_link→color`边先发标定R/T、再发单位变换。本次使物理TF始终为：

```text
camera_link → depth   单位变换（沿用原厂未注册模式的定义）
camera_link → color   SDK标定R/T，T仍由原厂逻辑从毫米换算到米
```

registration不会改变物理TF。D2C开启时，注册深度图及其CameraInfo仍使用color frame与RGB内参；没有把已注册图像重新标记为原生depth frame。

修改仅涉及两份`src/CameraPublisher.cpp`中的`tfPublisher()`。没有修改SDK二进制、加密配置、配准算法、曝光、时间戳、图像单位或话题名称；没有推定新的安装外参或反转厂商R/T。差异补丁见[validation/ros1_tf_fix.patch](validation/ros1_tf_fix.patch)。

## 构建和启动

环境：Ubuntu20.04、ROS Noetic、x86_64、GCC9.4。脚本会使用本工作区的库，不需要复制到系统目录，也不自动执行udev安装或sudo运行。

```bash
cd /home/korey/my_work/ROS_SDK/hp60c_ws
./build.sh
./start_hp60c.sh
```

可通过`HP60C_BUILD_JOBS=4 ./build.sh`调整并行度。移动路径或换主机后应重新构建，不复制build/devel。启动入口根据脚本位置定位工作区，不依赖当前终端目录。

单台HP60C只运行一套launch。`start_hp60c.sh`使用进程锁，并检查当前ROS master下的`/ascamera_hp60c`节点，重复启动会提示已有实例并退出。直接另开`roslaunch ascamera hp60c.launch`会绕过脚本保护，可能造成同名节点互相关闭、respawn反复重启和`uvc_open:Busy`，图像话题存在但没有消息。驱动已运行时，在另一个终端直接执行`rostopic hz /ascamera_hp60c/rgb0/image`即可。

`hp60c.launch`和`hp60c_nodelet.launch`的帧率请求值按用户要求设为30fps，分辨率保持双640×480，`color_pcl=false`、`pub_tfTree=true`。30fps是请求参数，实际支持能力和输出帧率需实测确认。配置目录默认为`$(find ascamera)/configurationfiles`，HP60C选择`hp60c_v2_00_20230704_configEncrypt.json`；实际以日志`get file:`为准。

设备权限规则仍保留在`src/ascamera/scripts/angstrong-camera.rules`，HP60C规则VID:PID为`3482:6723`。本次未安装规则；实际连接后需确认当前用户可访问设备。原厂ROS层配置/开流是多型号通用实现，launch名字不会替代运行时型号识别。

### 已识别相机、有话题但 rqt 没有图像

2026-12-05 实机连接后，驱动报`uvc_open:Access denied`和`open camera, ret: -82`。
驱动在打开设备前就创建话题，因此`rostopic list`能列出图像话题仍可能没有帧。
此时需检查`/dev/bus/usb`设备的读写权限；仅有`/dev/video*`权限不够。

执行一次以下安装命令，安装仅匹配HP60C（`3482:6723`）的规则，赋予`plugdev`组读写权限及本地活动用户访问权限：

```bash
cd /home/korey/my_work/ROS_SDK/hp60c_ws
sudo bash ./install_hp60c_udev.sh
```

脚本只重载udev规则并触发HP60C设备更新，不需要重启系统。当前用户需属于`plugdev`组或具有本地活动会话。规则生效后，重新运行`./start_hp60c.sh`；若原launch仍在运行，可用`rosnode kill /ascamera_hp60c`让`respawn=true`的launch重启相机节点。

rqt_image_view选择`/ascamera_hp60c/rgb0/image`查看彩色图，或`/ascamera_hp60c/depth0/image_raw`查看深度图，传输方式使用`raw`。可用`rostopic hz /ascamera_hp60c/rgb0/image`检查是否持续收到图像；本型号的`mjpeg0/compressed`话题是否有帧取决于SDK开流支持。

安装权限规则并重新启动后，2026-12-05 在当时15fps请求配置下，实测RGB（`bgr8`）和深度（`16UC1`）均为640×480，各收到119帧，约10.1fps；启动日志确认`camera opened`及`is_Registration 1`。该次结果保存在`logs/image_verification_20261205.json`，不代表后续30fps请求配置的输出帧率。

随后按用户要求将普通节点和nodelet的请求帧率改为30fps，并更新运行参数、重启普通节点。驱动日志确认读取`set_fps 30`并调用双640×480@30fps设置；25秒订阅验证中，两路各收到331帧，到达帧率和消息时间戳帧率均约14.96Hz，尚未达到30Hz。结果保存在`logs/image_verification_fps30_20261205.json`，当前保留30fps请求配置。

## 话题和坐标系

使用默认launch、首台相机且无额外命名空间时：

| 话题 | 内容 |
|---|---|
| `/ascamera_hp60c/rgb0/image` | BGR8 |
| `/ascamera_hp60c/depth0/image_raw` | SDK深度原样发布 |
| `/ascamera_hp60c/rgb0/camera_info` | RGB参数 |
| `/ascamera_hp60c/depth0/camera_info` | 注册时RGB参数，否则IR参数 |
| `/ascamera_hp60c/depth0/points` | 默认XYZ点云 |
| `/ascamera_hp60c/mjpeg0/compressed` | SDK有对应流时发布 |
| `/tf_static` | 相机内部静态TF |

物理帧为`ascamera_hp60c_camera_link_0`、`ascamera_hp60c_depth_0`、`ascamera_hp60c_color_0`。D2C成功开启时Depth消息使用最后一个color frame。关闭`pub_tfTree`还会改变图像frame_id，不能仅当作关掉TF。

驱动根据订阅者控制开流，没有订阅时可能停流；发布器存在不保证有图像。请先保留原话题名，直接重映射成不含`rgb0/depth0`的名字会破坏原厂按话题名识别流的逻辑。

## 验证

```bash
python3 validation/check_tf.py
./build.sh
source /opt/ros/noetic/setup.bash
source devel/setup.bash
catkin_make run_tests
catkin_test_results build/test_results
```

`check_tf.py`编译当前两份源文件中的实际TF和Depth CameraInfo函数，使用非零平移、90度旋转以及两种registration状态测试。仅以记录器替代外部TF发送，不加载闭源SDK、不伪造真实设备句柄调用库。它验证变换输出逻辑，不证明实际相机标定值或曝光同步。

原厂包没有注册catkin单元测试，因此`catkin_test_results`当前为0项；本次修复的8项行为回归由上述`check_tf.py`单独执行，不能将空的catkin测试目标当作修复证据。

原代码已在D2C开启及多相机用例中复现重复child；原代码D2C关闭时通过。修复后的测试结果、编译和无设备启动记录位于`logs/`（不纳入版本控制）。

## 仍需实机确认

- 2026-12-05 已验证RGB-D采集和D2C开启状态；像素对齐精度、标定精度和曝光时间同步仍未实测。
- 加密配置的真实开关值不能由launch注释证明。启动需检查`get config info, ret 0, is_Registration 1`，再进行像素边缘对齐验证。
- 原厂ROS驱动仍以回调时刻`ros::Time::now()`发布，未保留SDK原始ts/frameId；本次TF修复不解决曝光时间关联。
- SDK R/T方向、轴约定、分辨率对应内参及RGB纠畸状态仍需厂家契约或实机确认；不得把本次修复等同于完成安装标定。
- 原厂D被固定为0、float深度单位契约及线程生命周期等审查风险仍存在；本次没有扩大范围修复。
- 先前无设备运行时，SDK返回`v1.2.27.20241015`，与交付目录名`v1.2.28`不一致。JPEG库同名搜索路径的CMake警告仍需在后续实际采集环境检查。
