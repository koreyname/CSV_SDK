<div align="center">
<img src="assets/logo.svg" alt="KSpatial Studio" width="112">
<h1>KSpatial Studio</h1>
<p>多传感器融合三维空间重建平台</p>
<p>SLAM · Sensor Fusion · Gaussian Splatting</p>
<p>From Localization to Reconstruction</p>
<p>Developed by korey · © 2026 korey</p>
</div>

<!-- release-version:start -->
**当前版本：v3.0.3** · Developed by korey · © 2026 korey

[下载 DEB](./kspatial-studio_3.0.3_amd64.deb)

```bash
sudo apt install ./kspatial-studio_3.0.3_amd64.deb
```
<!-- release-version:end -->

## v3.0.3

ORB-SLAM2 的相机、特征提取和显示参数已固定集成到项目 YAML，与 `robot.yaml` 对齐，运行时无需外部标定文件或 CameraInfo。同步精确的 `bf: 40.0`、近远点阈值和 1500 个特征点，并修正颜色顺序、深度单位和 TUM 回放适配。升级保留原有输出目录及其他用户偏好。

## v3.0.2

修复模式选择页在 GNOME Dock 中不出现的窗口类型问题，已在真实桌面验证 Logo。初始化、建图和进程逻辑保持不变。

## 安装与启动

在当前发布目录执行上方 APT 安装命令，安装前可运行 `sha256sum -c SHA256SUMS`。Ubuntu 应用菜单搜索 **KSpatial Studio**，或执行 `kspatial-studio`。旧命令 `korey-3dgs` 保留兼容。

适用环境：Ubuntu 20.04 amd64、ROS Noetic、Python 3、PyQt5。主窗口需要现有 OpenGL 环境；启动动画是 CPU 原生 Qt 绘图，无 CUDA / NVIDIA 依赖。实际依赖见本目录 `dependencies.json`。

## 软件模块

- **SLAM 建图**：官方 ORB-SLAM2、Cartographer 联合展示；Live / Bag；GT、cameraGT、TUM RGB-D 数据集。
- **3DGS**：沿用 FAST-LIO2 / LIO-SAM-MID360 / FAST-LIO2 + STD 定位与 RTAB-Map 彩色稠密重建。保留场景、设置、保存进度、取消、点云及地图导出。
- **VSLAM 兼容**：通过 `kspatial-studio --mapping-mode vslam` 使用原视觉 + IMU 流程。

当前 GUI 提供面向 Gaussian Splatting 的数据准备，没有内置高斯训练。第三方算法属于其原作者，korey 是本平台作者；原作者、许可证与版权声明保留。完整功能和配置说明见[源工程 README](https://github.com/koreyname/kspatial_studio)。

## 更新和旧品牌迁移

在 ROS_SDK 根目录运行 `bash update --check` 检查，运行 `bash update` 安装。脚本保留原官方 origin/main 快进更新，按 DEB 元数据与 Debian 版本规则选择发布包，验证 SHA256 与架构后处理依赖和旧包替换。已是最新版无需重复安装，不自动降级。

旧包真实名称为 `korey-3dgs`。由新包 `Conflicts/Replaces` 与 APT 原生事务替换，不先卸载，不使用 purge / autoremove。安装失败时不报告成功。首次用旧脚本拉到品牌迁移提交后，若提示旧目录无包或缺少校验文件，请再次运行 `bash update`；新脚本随 Git 拉取已更新，第二次会使用 `software/`。

原安装路径 `/opt/korey_3dgs`、ROS 包名 `korey_3dgs`、XDG/Qt 用户设置、日志与地图/Bag/重建结果路径继续保留。不要删除这些目录来完成升级。

发布版本仅由源码 `package.xml` 管理，界面、DEB、文件名和更新提示自动读取对应信息。包内 `/usr/share/doc/kspatial-studio/copyright` 保留许可证；`sources.tar.xz` 提供对应第三方构建源码。作者：korey；维护者：korey <tyz848990@163.com>。
