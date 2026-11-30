# korey_3DGS Implementation Plan

Author: korey · Created: 2026-11-30 · Version: 1.0.0
Description: 本地多传感器集成实施计划及执行记录。

> For agentic workers: use superpowers:executing-plans to implement task by task.

**Goal:** 在现有 Noetic 工作空间提供一条命令启动的外部定位 RGB-D 重建系统。
**Architecture:** Python 解析配置并生成 ROSLaunch 参数；复用 FAST-LIO2/LIO-SAM 和 RTAB-Map。统一外参提供静态 TF；LIO-SAM 原始 TF 过滤器移除冲突的全局边，保留消息时间戳。
**Tech Stack:** ROS Noetic, Python 3.8, Catkin, NumPy, PyYAML, tf2, RTAB-Map 0.21.13。
**Spec:** 用户提供的《korey_3DGS 多传感器融合三维重建系统开发任务》，接口细节见 ../../architecture.md 和 ../../local_audit.md。

## Global Constraints

- Project Name: korey_3DGS; ROS Package: korey_3dgs; Author: korey; Created: 2026-11-30; Version: 1.0.0。
- Ubuntu 20.04 / ROS Noetic。保留第三方作者及许可证，禁止更改现有成功配置。
- T_A_B 将 B 中的点变换到 A；完整 SE(3) 求逆；图像时刻查询 TF。
- 配置优先级：算法默认 → 公共配置 → 模式配置 → system.yaml 的 overrides。
- 默认关闭所有额外回环/配准/优化，禁止删除已有数据库。

## Review Focus

- bag 包含旧 TF、点云类型不匹配或没有深度：启动前拒绝不兼容数据；旧 TF 不进入当前树。
- 非零旋转和非零平移：组合与求逆必须正确，避免重复外参。
- 无效 YAML 布尔值、未知参数、冲突的开关：明确报错，不能静默忽略。
- 数据库和导出目录已存在：保留数据；显式 overwrite 也采用备份。
- 图像时间超出定位覆盖范围：诊断报错，不回退到最新 TF。

### Task 1: 配置与外参

Files: config/*.yaml, src/korey_3dgs/{configuration,transforms}.py, tests/test_configuration.py。
Interfaces: load_configuration(path) -> dict; derive_transforms(extrinsics, backend, frames) -> list。
- [x] 编写并运行失败测试：SE(3) 逆、两后端外参、参数覆盖、错误配置、数据库保护。
- [x] 实现配置加载、校验、后端外参派生和所有有效参数。
- [x] 运行 unittest；期望全部通过。

### Task 2: 启动、TF、回放

Files: launch/*.launch, scripts/{start_reconstruction,extrinsic_tf,stamp_relay}.py, src/korey_3dgs/runtime.py。
Consumes: load_configuration。
Produces: build_launch(config, runtime_file) -> XML; inspect_bag(config) -> report。
- [x] 测试启动图二选一、离线无驱动、TF 过滤及 CustomMsg 时间字段保留。
- [x] 实现启动、可靠退出、数据库锁和备份、YAML 有效参数快照、bag 预检与受控 TF 回放。
- [x] 解析生成的 ROSLaunch 并检查两后端。

### Task 3: 诊断与导出

Files: scripts/{check_system,export_cloud}.py, src/korey_3dgs/{diagnostics,exporting}.py。
- [x] 测试 TF 图冲突检测、导出命令、PLY/PCD 颜色保留与 ID 对应。
- [x] 实现历史图像 TF 诊断、频率/内参/深度/参数/建图状态检查。
- [x] 使用安装版本的 rtabmap-export 导出彩色点云、图像和原始/优化光学位姿。

### Task 4: 构建、实测与文档

Files: CMakeLists.txt, package.xml, setup.py, README.md, docs/*.md, rviz/reconstruction.rviz。
- [x] 语法、依赖、Catkin 编译、有效参数校验。
- [x] 真实 bag 分别运行 FAST-LIO2、LIO-SAM 和 RTAB-Map；生成数据库并测试 PLY/PCD 导出。
- [x] 独立审查，修复重要问题，记录测试范围与未通过项。

## 执行记录

- 环境非 Git 仓库：直接在 ROS_SDK/catkin_ws/src 新增独立包，不能使用 worktree/提交；不改第三方源码。
- 用户已明确要求直接实施，省略额外方案选择和审批轮次。

- 最终：29项Catkin测试通过；六种实时配置/自定义相机remap静态检查通过；全工作空间构建通过。
- 四种真实bag链路及最终运行诊断通过，37项核心参数数据库记录一致，75个上游文件未改动。
- 独立审查四项重要发现及TF缓存/快照问题已复现修复；实际配对、类型、话题、覆盖率、备份回归全部通过。
- 真实硬件live、标定原始坐标定义、真实回环触发/几何精度、GUI交互未验证，明确记录在 docs/test_report.md。
