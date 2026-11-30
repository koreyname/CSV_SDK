# Livox RViz Conversion Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans to implement this plan in the current session.

**Goal:** 在 CustomMsg 模式下提供 RViz 点云，在标准格式下不启动转换。

**Architecture:** livox_ros_driver2 提供独立 C++ 转换节点和共用条件 launch。
联合启动和雷达独立启动引用它；自动启动的 RViz 根据格式选择话题。

**Tech Stack:** ROS1 Noetic、C++14、catkin、gtest、Python unittest。

**Spec:** docs/superpowers/specs/2026-11-29-livox-rviz-design.md

## Global Constraints

- 保留用户默认格式 `1` 和其他已有修改，不提交或推送。
- 保留原始话题 `/livox/lidar`；仅格式 `1` 发布 `/livox/lidar_points`。
- 格式 `0` 或关闭雷达时不启动转换。
- 不停止现有采集程序；端到端验证使用独立 master 和合成消息。

## Review Focus

- 默认参数及显式 `0`、`1` 的实际节点列表。
- 空数组、point_num 与实际数组不一致时的消息有效性。
- 非有限坐标的 is_dense 标志及 header 保留。
- 原始话题不被重映射，RViz 只重映射自己的订阅。
- ROS1 构建/安装集成不影响 ROS2 分支。

### Task 1: 条件点云转换与启动集成

**Files:** 新增驱动转换头文件、节点、gtest、共用 launch、根 tests 的 launch 测试；
修改驱动 CMake、rviz_MID360s.launch、联合 launch 和两个 README。

**Interfaces:** `livox_ros::CustomMsgToPointCloud2(const livox_ros_driver2::CustomMsg&)`
返回 `sensor_msgs::PointCloud2`；节点 `livox_custom_to_pointcloud2` 订阅
`/livox/lidar`，发布 `/livox/lidar_points`，均可通过 remap 调整。

- [x] 编写并运行真实转换与 launch 测试，确认因功能缺失失败。
- [x] 实现转换、节点、CMake 构建安装及条件 launch。
- [x] 构建并运行转换测试、launch 测试及仓库已有测试；全部通过。
- [x] 独立 master 上发布合成 CustomMsg，核对 PointCloud2 的字段和 header。
- [x] 更新使用说明，独立代码审查并修复必要问题。

Pre-flight: 单一任务，无跨任务接口。用户已授权实现具体方案，直接在指定工作区
完成；测试构建使用现有工作区，不创建 worktree，不自动提交。

## 验证结果

- `catkin_make -C catkin_ws -j2 -l2`：工作区编译成功。
- 加载 ROS 和工作区环境后，`/usr/bin/python3 -m unittest discover -s tests -v`：9 项通过，
  包含真实 launch 解析及独立 master 上合成数据的实际节点收发。
- `/usr/bin/python3 -m unittest discover -s MID360S/tests -v`：9 项通过。
- `catkin_make -C catkin_ws -j2 -l2 run_tests_livox_ros_driver2_gtest_test_custom_msg_to_pointcloud2`：4 项通过。
- `git diff --check`：通过。
- 上游 rospy 的临时 XML-RPC 连接产生 ResourceWarning，测试无失败。

独立审查指出默认 roscpp publisher 会覆盖 header.seq。新增端到端回归测试复现
输入序号 4、输出序号 0 的失败，设置 AdvertiseOptions.has_header=false 后完整 header
保持一致，最终测试全部通过。

范围决定：按现有文档的单雷达、源码/devel 部署验证；多雷达话题和原有 install-only
缺少 config 安装规则的问题不在本次改动中。未连接真实雷达或打开 RViz 图形窗口。
