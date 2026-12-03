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

`hp60c.launch`保留原厂双640×480、15fps、`color_pcl=false`、`pub_tfTree=true`。配置目录默认为`$(find ascamera)/configurationfiles`，HP60C选择`hp60c_v2_00_20230704_configEncrypt.json`；实际以日志`get file:`为准。

设备权限规则仍保留在`src/ascamera/scripts/angstrong-camera.rules`，HP60C规则VID:PID为`3482:6723`。本次未安装规则；实际连接后需确认当前用户可访问设备。原厂ROS层配置/开流是多型号通用实现，launch名字不会替代运行时型号识别。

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

- 相机目前不可连接，RGB-D采集、D2C实际状态、标定精度和时间同步未实测。
- 加密配置的真实开关值不能由launch注释证明。启动需检查`get config info, ret 0, is_Registration 1`，再进行像素边缘对齐验证。
- 原厂ROS驱动仍以回调时刻`ros::Time::now()`发布，未保留SDK原始ts/frameId；本次TF修复不解决曝光时间关联。
- SDK R/T方向、轴约定、分辨率对应内参及RGB纠畸状态仍需厂家契约或实机确认；不得把本次修复等同于完成安装标定。
- 原厂D被固定为0、float深度单位契约及线程生命周期等审查风险仍存在；本次没有扩大范围修复。
- 先前无设备运行时，SDK返回`v1.2.27.20241015`，与交付目录名`v1.2.28`不一致。JPEG库同名搜索路径的CMake警告仍需在后续实际采集环境检查。
