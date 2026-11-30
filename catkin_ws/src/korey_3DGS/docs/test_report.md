# korey_3DGS 测试与交付记录

Author: korey · Created: 2026-11-30 · Version: 1.0.0  
Description: 已执行的构建、静态检查、真实 bag 实验、导出与未验证事项。

## 创建位置与改动范围

项目：`/home/korey/my_work/ROS_SDK/catkin_ws/src/korey_3DGS`，ROS 包名 `korey_3dgs`。所有源代码、配置和文档均为本包新增；没有改动 sensor_bringup、Astra/Livox 驱动、FAST-LIO、LIO-SAM 或 RTAB-Map 原配置/核心源码。Catkin build/devel 中的生成文件随编译更新。75个受保护上游文件的SHA256复核全部一致。

新增文件包括：

```text
CMakeLists.txt  package.xml  setup.py  LICENSE  README.md
launch/{reconstruction,sensors,fastlio,liosam,rtabmap}.launch
config/{system,sensors,extrinsics,fastlio,liosam,rtabmap,
        small_object,large_object,indoor_scene}.yaml
scripts/{start_reconstruction,extrinsic_tf,check_system,export_cloud,
         stamp_relay,bag_play,rgbd_lidar_sync}.py
src/korey_3dgs/{__init__,configuration,schema,transforms,runtime,
               diagnostics,exporting,alignment}.py
rviz/reconstruction.rviz
docs/{architecture,configuration,calibration,troubleshooting,local_audit,test_report}.md
docs/{upstream_fingerprints,validation_results}.json
docs/superpowers/plans/2026-11-30-reconstruction.md
tests/{test_configuration,test_runtime,test_tools,test_rtabmap_topics,integration_bag,run_validation}.py
```

## 静态与模拟验证

| 检查 | 实际结果 |
|---|---|
| Python AST / XML / YAML / package.xml | 通过 |
| 依赖及后端可执行文件发现 | 通过，含独立后端 overlay |
| Catkin 全工作空间 `catkin_make -j2` | 通过，退出0；日志 `/tmp/korey_full_build.log` |
| 32项单元/回归测试 | 通过，含SE(3)、配置优先级/类型/拼写、TF、CustomMsg时间、数据库及同步配对 |
| 默认实时 launch 静态解析 | 通过，23个节点；未连接设备启动 |
| 三种 profile、两种 backend 的参数与 launch | 静态检查；真正运行案例见下表 |
| 仿真消息验证 | SE(3)非零旋转求逆、时间补偿、扫描时刻对齐、PCD颜色、相同RGB对应“更近但错误Depth”的反例均通过 |
| 上游配置完整性 | 75个文件未变化 |

编译输出包含系统既有VTK/PCL可选组件缺失警告，未导致构建失败。原后端使用本机已编译可执行程序，没有为本项目重新编译或改动定位核心。

## 最终真实 bag 验证

输入是本机真实采集的 `FAST_LIO_WS/data/fastlio_cusmsg.bag`；最终回归使用前12秒、0.5倍速、驱动关闭、use_sim_time=true、独立master。另做过两后端24秒实验。以下为最终有效实现的记录，点数随后端建图时序变化，不作为精度指标。

| 案例 | 位姿消息 | 数据库节点 | 最后在线彩色点数 | TF冲突 | 运行诊断退出码 |
|---|---:|---:|---:|---:|---:|
| FAST-LIO + RGB-D 基准 | 117 | 51 | 1,047,196 | 0 | 0 |
| LIO-SAM + RGB-D 基准 | 2,305 | 51 | 2,265,013 | 0 | 0 |
| FAST-LIO + LiDAR辅助 + RTAB回环/优化开关 | 117 | 44 | 1,048,822 | 0 | 0 |
| LIO-SAM + RTAB回环/优化开关 | 2,307 | 51 | 2,204,622 | 0 | 0 |

每个案例均收到360张RGB。最终运行诊断完成了类型/频率/深度单位/内参/全部观测图像历史TF/时间覆盖/TF所有权/关键帧/彩色点云/有效参数检查；只有原标定坐标约定未确认的WARNING。37项核心参数还通过已保存数据库的参数记录逐项核对，无差异。

从bag开头全程监测的历史TF检查仍有初始化阶段失败：FAST-LIO基准184/189，LIO-SAM基准130/134；此时尚无足够定位历史，不会使用最新TF代替。这与定位稳定后运行诊断全部可查询不同。诊断先预热自己的TF缓存，避免把监听窗口边界造成的缺失误报为系统缺失。

默认两后端结果在：

```text
/tmp/korey_3dgs_final_validation/verification-20261130T030336713447Z/{fastlio,liosam}/
```

两个优化/融合案例在：

```text
/tmp/korey_3dgs_final_validation/verification-20261130T025729471531Z/{fastlio_fusion,liosam_optimized}/
```

各目录包含实际system.yaml、数据库、有效配置session、同步时间CSV、roslaunch.log、diagnostics.json和result.json。精简的最终证据已保存到本包 `docs/validation_results.json`，避免依赖临时目录长期保留。

优化案例证实开关映射、优化器运行和唯一的RTAB map->odom TF发布者；**这段短bag不证明成功触发真实回环，也不证明全局重建精度改善**。开始/暂停时可见同一RTAB发布者的TF_REPEATED_DATA提示，观测中没有多父节点或多个发布者竞争同一子帧。

## 导出实测

- FAST-LIO的24秒数据库以原分辨率、decimation=1、voxel=0.002m导出 **10,795,152点** 彩色PLY，并无损保留xyz/RGB转换为同点数PCD，81组数据库图像/深度/内参/原始与优化光学位姿按ID配对。产物在 `/tmp/korey_3dgs_integration/fastlio/export/`。
- LIO-SAM数据库以decimation=4、voxel=0.02m完成完整CLI导出，130,133点、76组配对关键帧，产物在 `/tmp/korey_3dgs_integration/liosam/export/`。
- 最终同步记录路径的真实bag原始图像提取通过：29组关键帧、无损RGB PNG和float32 Depth NPY，使用建图实际RGB/Depth/CameraInfo配对，产物在 `/tmp/korey_3dgs_final_validation/fastlio/export_original/`。该快速导出点云为32,514点，采样配置是decimation=4、voxel=0.02m。
- 数据库默认不覆盖；显式overwrite的单元测试确认数据库与同步CSV被备份、互斥锁有效；导出已存在目录会拒绝。
- 原生PLY文件名为 `map_cloud.ply`；PCD为 `map.pcd`。普通导出的Depth PNG为毫米整数，保留原始浮点深度请使用 --source-bag 并保留 `.rgbd_times.csv`。

## 审查与修复

独立代码审查发现四项重要问题，已分别复现并修复：实时相机自定义话题未重映射、原始Depth不能凭最近时间猜配对、公共/模式配置和核心类型校验不足、只覆盖部分图像不能报告PASS。新增回归还覆盖ROS参数递归展开斜杠键导致快照结构改变，以及覆盖数据库时同步CSV必须一起备份。所有回归通过；没有遗留的重要代码审查项。

## 尚未验证或待确认

1. **真实硬件live链路未运行**：当前未连接Astra/MID360S，USB和雷达网络配置仅静态核查。实时launch、参数及依赖检查通过，不等于真实设备建图已通过。
2. **外参原始标定坐标定义仍未确认**：保留所有给定数值，`calibration_frame_convention_confirmed=false`，参见 calibration.md 的尺量/平面/投影验证方法。
3. **真实回环触发与大范围优化效果未验证**：需包含闭环路线的更长bag和对照实验；本次没有测量绝对轨迹或物体重建精度。
4. **真实GUI交互未验证**：RViz配置/launch静态通过，自动bag实验关闭GUI；可选RTAB-Map GUI使用同一机身/定位世界及RGBD输入。
5. 临时地图/图像文件在 `/tmp`，需要长期保留时请复制；源代码、说明、测试和精简证据均在功能包中。没有安装CUDA或运行3DGS训练。

## 最终命令

```bash
source /home/korey/my_work/ROS_SDK/catkin_ws/devel/setup.bash
roslaunch korey_3dgs reconstruction.launch
rosrun korey_3dgs check_system.py
rosrun korey_3dgs export_cloud.py --help
```

系统配置为 `config/system.yaml`；安装外参为 `config/extrinsics.yaml`。完整话题、两种TF树及数学方向见 README。默认系统配置仍为live/FAST-LIO/small_object，测试用的bag配置没有写回项目默认配置。

## 相机话题 YAML 配置补充验证

原始 RGB/Depth/CameraInfo 继续由 sensors.yaml/topics 管理；新增 rtabmap.yaml/topics/rgbd_image 和 scan_cloud，统一驱动同步器 Publisher、建图节点及 GUI remap。旧的自定义 RTAB 配置未声明 topics 时从包内 YAML 补齐。

相机几何补充审计发现：既有bag的RGB与Registered Depth CameraInfo主点相差5/4像素，深度图与其CameraInfo的frame_id不同，RGB R/P还包含需核查的设备间变换数据。以上链路验证不等于RGB-D几何配准已正确，详情见calibration.md。此前把本机depth_registered/image_raw解释为16UC1的文字已纠正：本地launch将驱动的32FC1输出重映射到该名称。

新增3项回归，合计32项通过；XML/YAML/Python语法和Catkin包构建通过。实际bag开启LiDAR辅助融合，将同步话题改为 /yaml_config_test/rgbd 和 /yaml_config_test/scan_at_rgb，12秒输入获得45个数据库节点、1,041,660点彩色点云、运行诊断退出0，无TF冲突。证据目录为 `/tmp/korey_yaml_topics_26aczspa`。GUI话题连接经过真实launch展开检查，本次未启动GUI窗口。修改YAML后需重启统一launch。
