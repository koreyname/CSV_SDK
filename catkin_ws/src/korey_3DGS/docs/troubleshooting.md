# korey_3DGS 问题排查

Author: korey · Created: 2026-11-30 · Version: 1.0.0  
Description: 本机启动、时序、TF、数据库及重建常见问题。

| 现象 | 检查与处理 |
|---|---|
| 找不到 korey_3dgs | 编译 ROS_SDK/catkin_ws 并 source devel/setup.bash；功能包名小写 |
| 找不到后端节点 | backend YAML 的 package_path/prefix_path 必须指向本机已构建目录；先单独构建原后端 |
| 不断提示未收到 RGB-D | 核对 sensors.yaml 话题、消息类型和近似同步间隔，bag 必须包含配准深度 |
| FAST-LIO/LIO-SAM 点云类型不匹配 | 本地两者均为 CustomMsg，xfer_format=1；PointCloud2 bag 将被拒绝 |
| RViz 不支持 CustomMsg | 显示 /livox/lidar_points，转换仅供 RViz；定位仍订阅原 CustomMsg |
| IR 模式不支持 | 保持本机验证过的69 (640×480@30)，不要换回默认68 |
| RGB 图像正常但没有深度 | 检查 depth_registration、OpenNI device_id、配准话题及 DepthInfo；独立 UVC RGB 正常不表示深度设备已运行 |
| TF extrapolation | 检查图像 header 对应历史时间、定位是否覆盖、是否刚初始化、回放速度与 wait_for_transform_duration；禁止改成最新 TF 掩盖问题 |
| TF 多父节点/闪烁 | 关闭原 sensor_bringup、旧 LIO-SAM run.launch、手动 static publisher；本项目不能与另一套驱动/SLAM 同时启动 |
| 雷达无数据 | 核对 MID360s_config.json 的主机/雷达 IP 与网卡；停止 Livox Viewer 和其他占端口驱动 |
| IMU 不稳定或重力异常 | 本地驱动加速度是g；两种本地算法已有处理，不能在 relay 再乘9.8 |
| 数据库有帧但点云不更新 | 保持移动超过关键帧阈值，检查 Grid 深度范围、有无有效深度，以及是否存在 cloud_map 订阅者 |
| 小物体没有细节 | 确认测距有效、配准正确、原分辨率保存；减小导出体素不能创造传感器没有测到的细节 |
| 全局 map TF 缺失 | Iterations=0 时应由本包发布静态 map->定位世界；开启优化时只允许 RTAB-Map 发布 |
| 已有数据库出现分离 session | 关闭回环无法保证跨扫描重定位；新实验用新库，或在验证后启用 RTAB-Map 回环及优化 |
| export 输出目录已存在 | 选择新目录，脚本不会覆盖；失败的部分导出保留以供查看日志 |
| PLY 没有点 | 查看 map_export.log；检查输入数据库有 RGB/Depth、有效测距范围和存储图像 |
| 原始图像匹配失败 | 必须使用本次建图的原 bag；核对时间偏移，图像真实 stamp 与融合参考时刻不能混用 |

`check_system.py --static` 不需要 master。运行诊断默认使用正在运行的配置快照，以墙钟计时，暂停 bag 不会无限等待。频率同时报告 header 频率和墙钟接收频率，低速回放时二者不同是正常现象。

本包不修改第三方核心。FAST-LIO 即使 runtime_pos_log=false 仍会打开其源码目录 Log 下调试文件，这是本地版本行为；集成测试会备份恢复这些旧日志，正常使用前如需保留原日志请自行归档。算法配置和源代码的完整性可对照 upstream_fingerprints.json。
