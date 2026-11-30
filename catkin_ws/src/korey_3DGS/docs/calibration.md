# korey_3DGS 外参标定与验证

Author: korey · Created: 2026-11-30 · Version: 1.0.0  
Description: 唯一外参来源、坐标约定、组合数学与待核实标定问题。

唯一安装外参文件为 `config/extrinsics.yaml`。T_A_B 将 B 坐标表示变成 A，平移 m，RPY rad，R=Rz(yaw)Ry(pitch)Rx(roll)。camera_to_lidar 描述 LiDAR 原点在 camera_link 中的位置，不是名为“camera到lidar”的点变换方向。矩阵求逆是 `[Rᵀ, -Rᵀt; 0,1]`。

保留用户给定位置 (-0.02539429, 0.07684770, 0.07283270)m 与 RPY (0.00861617,-0.02941703,-0.02372037)rad。MID360S 内置 IMU 在 LiDAR 坐标系的位置为 (0.011,0.02329,-0.04412)m，轴同向。

```text
T_world_camera = T_world_imu × inverse(T_lidar_imu) × inverse(T_camera_lidar)  # FAST-LIO
T_world_camera = T_world_lidar × inverse(T_camera_lidar)                    # LIO-SAM
```

相机内部机身到 optical 的固定轴旋转来自本地 Astra 驱动，而不是把安装外参直接当作 optical 外参。RGB optical 是 x右/y下/z前，camera_link 通常是 x前/y左/z上。驱动当前 body->RGB/Depth 平移为零；更精确的内部标定可通过相机 TF 调整，但不得与另一个相机静态发布者同时启用。

当前无法从 CALIB_WS 的 corner01 配置、平面配准报告和结果记录确认这组给定数值的原始 Camera 坐标定义。z=+0.0728m 与 LiDAR 在上方一致，但 y=+0.0768m 表示相机左侧约7.7cm，须用尺和投影检查；不能仅凭“在上方”把 y 改为0。原 sensor_bringup 注释仍写“临时0.08m”，当前参数已经不同；历史 bag 内确实还是单位旋转加 z=0.08m。

验证步骤：

1. 找到原标定输入的点云 frame_id、图像 optical frame、结果是 T_camera_lidar 还是其逆，查标定工具对轴的定义。
2. 用棋盘/平面目标静止采集，确认相机深度已注册到 RGB、CameraInfo 有效；在 RViz 同时显示 LiDAR 与 RGB-D，检查近处/远处墙面是否一致。
3. 按 `p_optical = T_optical_camera × T_camera_lidar × p_lidar`，只投影 z>0 的点，用 CameraInfo K/P 叠加到 RGB；检查是否镜像、旋转90度、偏移随深度变化。
4. 做缓慢旋转和平移，检查有无随运动变化的双墙；静止可对齐而运动错位更可能是时序问题。
5. 用 check_system 检查矩阵、逆、组合、RᵀR=I、det(R)=+1 与安装位置；确认后设置 validation.calibration_frame_convention_confirmed=true。

重新标定只改 extrinsics.yaml；FAST-LIO T_imu_lidar、LIO-SAM T_lidar_imu 及所有挂接 TF 均自动派生，不在第二处复制数值。现有本机旋转为零；未来改变 LiDAR-IMU 旋转时需专门验证 LIO-SAM 的 IMU 测量旋转与预积分约定，不能用未验证的新外参宣称定位精度已达标。

## 相机图像与内参的补充审计

录制原始图像便于重新处理，重建则需要RGB与Depth位于匹配的目标投影几何；这是两个不同要求。深度已经对齐到RGB后，应使用该目标RGB图像的投影内参。未配准深度反投影时才使用原始Depth内参，并另需Depth到RGB的外参、配准与遮挡处理。[ROS CameraInfo定义](https://raw.githubusercontent.com/ros/common_msgs/noetic-devel/sensor_msgs/msg/CameraInfo.msg)区分原始图像的K/D和整流图像的P；不能只因消息来自深度设备就始终使用Depth的原始内参。

本机实际处理链（并非从话题名推测）：

```text
OpenNI 深度流（depth_registration=true 时已在设备内做 Depth-to-Color）
  ├─ depth/image_raw                                  16UC1，毫米
  └─ depth/image → launch重映射到depth_registered/image_raw   32FC1，米
                    └─ image_proc/rectify
                        └─ depth_registered/hw_registered/image_rect_raw
```

最后一步是图像整流，不是再次执行Depth-to-Color；本地depth_registered.launch.xml使用最近邻插值。image_rect_raw的后缀也不保证16UC1，已有bag中该话题明确为32FC1。

对 `FAST_LIO_WS/data/fastlio_cusmsg.bag` 的首组实际消息检查结果：

| 项目 | RGB CameraInfo | Registered Depth CameraInfo |
|---|---|---|
| 宽×高 | 640×480 | 640×480 |
| fx、fy | 545.37317、545.37317 | 545.37317、545.37317 |
| cx、cy | 319.97012、238.93266 | 314.97012、234.93266 |
| frame_id | camera_rgb_optical_frame | camera_depth_optical_frame |
| D | [0,0,0,0,1e-10] | 全零 |
| R | 非单位阵 | 单位阵 |

深度图自身的frame_id为camera_rgb_optical_frame，与其CameraInfo不同。主点的5/4像素差可以追溯到astra_driver.cpp/getDepthCameraInfo仍减去depth_ir_offset_x/y。UVC路径把RGB畸变系数置零再填D[4]=1e-10，且复制了convertAstraCameraInfo产生的R/P；后者将设备r2l旋转和平移写入CameraInfo。该bag的RGB P[11]为-1.2926825，而标准CameraInfo投影矩阵第三行应为[0,0,1,0]。这些是需要核查的驱动/标定元数据异常，不能用尺寸、话题名或frame_id相同替代几何验证。

当前没有运行中的相机/ROS master，bag也未保存上游image_raw，所以不能实际逐像素比较raw与rect，亦不能据此证明哪一路已准确对齐。深度CameraInfo的D为零，标准image_proc在这种情况下直接透传；RGB却可能使用非零D触发R/P整流，因此更应核实两路最终投影是否一致。仅切换depth话题或改订阅Depth CameraInfo不会自动解决这些问题。

下一次建议短时同时录下以下数据以保留核查条件（这些raw深度在配准开启时仍可能已经配准）：

```bash
rosbag record --lz4 -O rgbd_geometry_check.bag \
  /camera/rgb/image_raw /camera/rgb/image_rect_color \
  /camera/rgb/camera_info \
  /camera/depth/image_raw /camera/depth/camera_info \
  /camera/depth_registered/image_raw \
  /camera/depth_registered/hw_registered/image_rect_raw \
  /camera/depth_registered/camera_info /tf /tf_static
```

先静止拍摄有清晰边界的近远平面/棋盘，再检查RGB边界与深度不连续边界，并核实设备配准开关、CameraInfo生成方向与像素坐标定义。若需要真正未配准的原生Depth标定数据，需要专门关闭硬件配准采集；不能把它直接送入当前要求Registered Depth的重建入口。

此前bag测试确认了消息、时序、定位与点云生成链路，并没有验证这些相机几何元数据的正确性。当前保留已有外参和默认话题，不根据这些异常猜改标定数值。
