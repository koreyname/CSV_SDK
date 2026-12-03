# HP60C TF 修复与工作区迁移 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 备份未修复SDK，在指定Noetic工作区修复D2C引起的重复TF边，并提供可复现构建、启动和无设备验证。

**Architecture:** 保留原厂物理坐标关系：camera_link→depth为单位变换，camera_link→color保留SDK标定R/T；两条物理边与registration无关。注册深度消息继续使用color frame及RGB内参。普通node与nodelet同步修复；不改闭源库、加密配置、时间戳或话题。

**Tech Stack:** Ubuntu 20.04、ROS Noetic、GCC9.4、catkin、C++14、Python3。

**Spec:** 用户本轮要求及上一轮已确认的TF冲突：先备份未修复源SDK，再修复并迁移到`/home/korey/my_work/ROS_SDK/hp60c_ws`。

## Global Constraints

- Downloads中的原始SDK保持不变；完整tar.gz及SHA-256清单位于Downloads/hp60c_sdk_backups。
- 仅在用户指定的新工作区修改。目标初始为空，父仓库main初始干净；不切换分支、不提交或推送，不改父仓库现有驱动和联合启动。
- 不复制build/devel，不安装系统库或udev，不执行原厂sudo启动脚本。
- 物理TF不随D2C变化；不重新解释未经实机确认的厂商R/T方向、轴约定和安装外参。
- 实机当前不可用，模拟回归及无设备启动须与采集、标定和曝光同步实测区分。

## Review Focus

- D2C开启时同一child不得收到两套物理变换。
- D2C关闭时原有外参与单位换算保持不变。
- pub_tfTree关闭和未知句柄不得发出TF。
- 多相机帧名隔离；非RGB型号的depth边保持原行为。
- 源码和二进制不能引用旧构建缓存；迁移后的进程必须加载新工作区的库。

## Tasks

- [x] 完整备份当前未修复SDK，逐文件校验归档内容及备份前后哈希。
- [x] 将ROS1 node/nodelet及其共享头文件、库、配置、脚本复制到指定工作区，保留原厂包结构。
- [x] 编写无设备行为回归：编译当前源文件中的实际tfPublisher/Depth CameraInfo函数，以记录器替代TF网络发送；断言两条不同物理边、非零平移/旋转保留、D2C两种模式、禁用TF、未知句柄、多相机与内参选择。
- [x] 对未修复代码运行回归，确认D2C开启时失败而未开启时通过。
- [x] 只修复两份CameraPublisher.cpp的depthTransform.child_frame_id选择，使其始终为物理depth frame；保留深度图像的registration frame及K选择。
- [x] 回归转绿；生成可审阅补丁及迁移清单。
- [x] 添加路径可迁移的build.sh、start_hp60c.sh、工作区README与生成物忽略规则。
- [x] 在新工作区重新catkin构建node与nodelet，运行catkin检查及回归。
- [x] 使用隔离ROS master启动新入口，验证加载路径、参数、存活和干净退出，不打开/模拟真实相机采集。
- [x] 由独立审阅者只读复核最终改动；验证原SDK及备份不变、仅目标目录新增文件。

## Execution notes

本任务的行为修复已由前文具体确认，采用brainstorming中的明确小改动路径直接执行，无需再次询问同一授权。用户明确指定目标目录，故在该独立catkin工作区工作，不另建会偏离目标路径的Git worktree。没有原厂测试框架及真实设备，回归只替代外部TF发送，实际变换计算代码直接从当前源文件编译，避免断言源码文本或把复制的算法当被测实现。

进度：原厂两个实现的registered与multi_camera共4个子用例出现duplicate child失败；修复后8个用例×2个实现全部通过。原代码的float atan2存在约1.55e-8的预期舍入，因此测试使用1e-6容差，不改原厂旋转计算。所有生产代码改动目前仅两份TF函数的child选择。

最终验证：node和nodelet在新工作区重新构建成功；父仓库9项现有测试通过。原厂catkin测试目标未注册测试（0项），TF行为验证由独立的8项×2实现回归承担。新启动入口从/tmp调用，在隔离master 11361上成功加载目标目录的动态库与配置，观察节点持续存活，SIGINT后以0退出且master停止；日志见logs/startup_results.json。未连接相机，采图、D2C精度和曝光同步不在已验证范围。

独立审阅未发现Critical、Important或Minor问题，并复核了原代码失败、修复后通过及完整备份。最终逐文件校验确认原始SDK的1272个普通文件和2个符号链接未变，备份SHA-256一致；迁移的原厂文件仅两份CameraPublisher.cpp不同。父仓库仅新增hp60c_ws/，未修改其已有跟踪文件。完整核对结果见logs/migration_verification.json。
