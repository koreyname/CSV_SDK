# 第三方来源与本地修改

本仓库是传感器驱动与迁移配置的集合。第三方组件继续遵循各自目录内的许可证，不对整个集合声明单一许可证。

| 组件 | 来源 / 版本依据 | 许可与说明 |
| --- | --- | --- |
| `ros_astra_camera` | 原仓库 `gitlab@code.orbbec.com.cn:opennisdk/ros_astra_camera.git`；本机基线提交 `2724b8d763e46bb282e32aaa8ab610dd83f86a64` | [Apache-2.0](ros_astra_camera/LICENSE)；保留本机 CMake、配置和使用说明修改 |
| `ros_astra_camera/include/openni2_redist` | 相机 SDK 随附的各平台 OpenNI2 二进制运行库 | 保留分发目录中原有许可文件；当前迁移目标只验证 x86_64 |
| `livox_ros_driver2` | 用户提供的 MID360S 适配驱动包；可核对 [官方 SDK 仓库组织](https://github.com/Livox-SDK) | [MIT](livox_ros_driver2/LICENSE.txt)；含当前 ROS1 CMake、MID360S 配置及可配置 IMU 帧名修改 |
| `MID360S/Livox_SDK2` | 用户提供的 MID360S SDK2 源码版本 | [MIT](MID360S/Livox_SDK2/LICENSE.txt)；其 spdlog、FastCRC 等组件保留各自许可 |
| `vendor_assets/LivoxViewer_2.5.5_Ubuntu.zip` | 用户已有的 Livox Viewer 2.5.5 原版 Ubuntu 安装包 | 原厂软件按其自身条款使用，不纳入上述 MIT/Apache 代码许可；[原厂下载页](https://www.livoxtech.com/cn/mid-360s/downloads) |

Viewer ZIP 的 SHA256 为 `415b76fbe115217ae407d02a7b5167f6bd1d0c95689014a794192380fd1bad3f`。原始 Viewer 可执行文件 SHA256 为 `ffe31780bdb18b4116119a8206add843a400cb0bae8186acf274a85f1b5f5b20`。兼容修正仅对该构建生效，保留原可执行文件备份；实现和版本保护见 `MID360S/tools/patch_viewer.py`。

相机到雷达的 8 cm 为当前安装的临时值。雷达到内置 IMU 的 `(11.0, 23.29, -44.12)` mm 及同向坐标轴，依据 [MID360S 官方用户手册第 21 页](https://terra-1-g.djicdn.com/65c028cd298f4669a7f0e40e50ba1131/Mid-360S/UM/20260601/Livox_Mid-360s_User_Manual_zh-cn.pdf)。不将上述安装关系等同于所有设备逐台精确标定的结果。

整理为单一仓库时，原机的相机 Git 元数据完整备份在根仓库本机的 `.git/vendor-backups/ros_astra_camera.git`，没有删除其历史。该本机元数据不上传；远端按普通文件保存本次实际使用的相机源码和运行库。
