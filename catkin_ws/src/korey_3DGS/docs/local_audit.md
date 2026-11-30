# korey_3DGS 本地集成前审计

Author: korey · Created: 2026-11-30 · Version: 1.0.0  
Description: 根据本机修改版源码、安装头文件、launch 和实际 bag 核对接口；非官方默认推测。

## 环境与现有工程

Ubuntu 20.04 / Noetic，ROS 版本1.17.4。当前 shell 默认 ROS_PACKAGE_PATH 指向 ROS_SDK/catkin_ws/src、cartographer_ws/install/share、/opt/ros/noetic/share；不默认包含 FAST_LIO_WS 或 LIO_SAM_WS。三个工作空间已有 Catkin build/devel。my_work 根不是 Git 仓库，因此本次直接新增独立功能包，不创建 Git worktree 或提交。

`ROS_SDK/catkin_ws/src/astra_camera` 链接到 `ROS_SDK/ros_astra_camera`；Livox 链接到 `ROS_SDK/livox_ros_driver2`，不是另一份 `MID-360S/ws_livox`。Livox ROS1版本1.2.5。已有定位可执行文件位于各自 devel/lib。

所有已审计上游配置/launch 及关键源码的 SHA256 记录在 upstream_fingerprints.json；用于验证本次没有覆盖原文件。新增源码作者信息仅适用于本包，没有替换第三方作者或许可证。

## 传感器与标定

sensor_bringup/camera_lidar_imu.launch 默认 PointCloud2=0，并发布 camera_link->livox_frame、livox_frame->imu_link。参数当前已是用户给定外参，但部分注释仍称“临时0.08m”。集成不直接 include 这份 launch，防止它再次发布安装外参。

Astra astraproplus.launch 的独立 UVC 节点将 width/height/frame_rate 写死为640/480/30，IR 模式只可通过 driver 私有参数预设。Astra.cfg 69对应640×480@30，Depth默认69；本机记录IR68报错。新 sensors.launch 复用 device.launch.xml、rgbd_launch manager/processing、astra_frames，同时把RGB参数开放到YAML；没有改原驱动。

camera_driver.cpp 从 OpenNI get_camera_info 服务读取内参，并设置 camera_rgb_optical_frame；CameraInfo 不硬编码。相机内部 TF 是 body->RGB/Depth 零平移加常规 optical 旋转，不能与Camera-LiDAR外参混淆。

本地 Livox lddc.cpp 支持 imu_frame_id，分别发布 livox_frame / imu_link；加速度直接保留设备g单位。sensor_bringup 的内置IMU TF与LIO旧URDF的零位移IMU TF若同时启动会冲突，新工程不启动旧URDF。

CALIB_WS 有 corner01 点云平面匹配、误差与优化报告，但没有足够记录证明用户给定数值的 camera 是机身还是光学、结果是否已取逆。保留数值，报警并提供验证步骤，不凭安装描述修改数值。

## FAST-LIO2

源码 `FAST_LIO_WS/src/FAST_LIO/src/laserMapping.cpp`：

- `pointBodyToWorld` 约180行：world点 = state.rot × (offset_R_L_I × lidar点 + offset_T_L_I) + state.pos。
- `set_posestamp` / `publish_odometry` 约575–620行：state位置和旋转直接输出为 camera_init/body；时间为 lidar_end_time。因此 body 是IMU，外参为 T_imu_lidar。
- 约844行按 lidar_type==AVIA 选择 livox_ros_driver2/CustomMsg；mid360s.yaml 中lidar_type=1。逐点offset_time在preprocess.cpp除1e6转为ms，不能改用丢失时间的XYZI。
- 动态TF固定camera_init->body。`cloud_registered_body` 已变换到IMU系且去畸变；`cloud_registered` 为世界系连续扫描，发布完整地图的函数在此版主循环未被调用。
- 保留mid360s.yaml中的scan_line=4、blind=0.5、acc/gyr_cov=0.1、bias_cov=0.0001、time_sync=false/time_offset=0、外参关闭在线估计；launch中point_filter_num=3、max_iteration=3、0.5m定位滤波体素。
- 即使runtime_pos_log=false，源码仍打开Log/*.txt；测试备份恢复旧日志，原算法代码不变。

## LIO-SAM MID360 修改版

`LIO_SAM_WS/src/LIO-SAM-MID360`：

- imageProjection.cpp 约110行直接订阅livox_ros_driver2/CustomMsg；约211–233行offset_time×1e-9转换为秒，line保留为ring。
- utility.h imuConverter 约255行内置六轴加速度乘imuGravity，再以extRot旋转测量。默认imuType=0、gravity=9.8035。
- imuPreintegration.cpp 约203行lidar2Imu平移为extTrans，imu2Lidar为其负；此时测量已转到LiDAR轴。约484–499行输出pose已compose(imu2Lidar)，是LiDAR位姿，child_frame_id却硬编码odom_imu。
- TransformFusion 约90–130行无条件发布单位mapFrame->odometryFrame，再发高频odometryFrame->baselinkFrame。mapping约1690–1705行输出LiDAR pose，child为odom_mapping，另发硬编码odom->lidar_link。
- 原run6axis.launch同时启动旧URDF/RViz，不能直接复用整份run；本包仅启动四个原可执行文件。
- paramsLivoxIMU.yaml原本loopClosureEnableFlag=true（注释说第一轮关闭，但值不是），savePCDDirectory重复两次且savePCD=true；PyYAML沿用最后一个目录。本项目运行层关闭回环和自动保存，保留噪声、特征阈值、滤波、映射间隔与重力。

## RTAB-Map 实际安装

dpkg确认 rtabmap、rtabmap_ros、rtabmap_slam 等均为0.21.13；已安装rtabmap-export。参数以 `/opt/ros/noetic/include/rtabmap-0.21/rtabmap/core/Parameters.h`、安装的rtabmap_launch/launch/rtabmap.launch与二进制`rtabmap-export --params/--help`核对。

同版本[CoreWrapper.cpp](https://raw.githubusercontent.com/introlab/rtabmap_ros/0.21.13-noetic/rtabmap_slam/src/CoreWrapper.cpp)确认odomTFUpdate(stamp)使用精确传感器stamp查询TF；Optimizer/Iterations=0不启动mapTF发布线程。[MapsManager.cpp](https://raw.githubusercontent.com/introlab/rtabmap_ros/0.21.13-noetic/rtabmap_util/src/MapsManager.cpp)确认在线输出参数名cloud_output_voxelized、cloud_subtract_filtering等。[Export main.cpp](https://raw.githubusercontent.com/introlab/rtabmap/0.21.13-noetic/tools/Export/main.cpp)与本机--help核对了--poses_camera、--images_id、--opt、--voxel等选项。

本版无GetParameters.srv，不能编造该服务。实际消费值用启动日志“Setting RTAB-Map parameter”与保存数据库`rtabmap-export --params 数据库`核对，诊断通过一致性副本读取数据库记录。原生导出的点云名称是map_cloud.ply，深度PNG为uint16毫米，RGB为再次编码JPEG，原始浮点深度应从bag按时间配对提取。

## 已有数据与硬件状态

- `FAST_LIO_WS/data/fastlio_cusmsg.bag`：116.31秒，约3.80GB；包含CustomMsg、IMU、RGB、已配准32FC1深度、RGB内参和6条静态TF，适合两后端重建验证。图像/IMU header时间同域。
- 此bag的camera->lidar还是旧临时z=0.08m，必须过滤；4条相机内部TF可复用。
- `FAST_LIO_WS/data/fastlio2_point2.bag` 是PointCloud2，不能直接给本地CustomMsg后端。
- `3DGS_WS/data/object_01/gs_input.bag` 只有RGB/CameraInfo/Odometry，缺少Depth和原始LiDAR/IMU；且header与录制时间相差数小时，不作为本项目输入。
- /sys/bus/usb 当前只枚举笔记本摄像头/输入设备，未见Astra。真实设备live采集未验证；实际bag回放不是模拟传感器数据，仍不能替代实时USB/网络验证。
