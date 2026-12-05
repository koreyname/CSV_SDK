# 第三方组件与许可边界

本包仅管理与显示传感器数据，不包含 korey_3DGS、FAST-LIO、SLAM、Viewer 或其他算法/上位机。

| 随包组件 | 本地来源 | 许可文件 |
|---|---|---|
| Astra ROS driver 1.0.5 | ROS_SDK/ros_astra_camera | Apache-2.0，astra-camera.txt |
| HP60C ROS driver / Angstrong运行库 | ROS_SDK/hp60c_ws/src/ascamera | ROS包声明GPLv2；厂商二进制来源哈希见hp60c-binaries.json |
| MID360S Livox ROS driver 1.0.0 / CustomMsg | ROS_SDK/livox_ros_driver2 | MIT，livox-driver.txt |
| Livox SDK2 | ROS_SDK/MID360S/Livox_SDK2 | MIT，livox-sdk2.txt |
| spdlog / fmt / FastCRC | SDK2/3rdparty | 各自许可文件随包保留 |
| OpenNI2 / liborbbec / libOniFile x64 二进制 | Astra include/openni2_redist/x64 | 见下方限制；摘要在 openni-binaries.json |

许可证安装于 /usr/share/doc/korey-ros-sdk/licenses。ROS、RViz、Qt、OpenCV、NumPy、libuvc 等通过系统 APT 依赖安装，继续遵循各自包的 copyright。

必须区分开源驱动与厂商二进制：原工程 THIRD_PARTY.md 要求保留 redist 自有许可，但当前 redist 目录并未随附对应 LICENSE/EULA/NOTICE。公开 OpenNI2 仓库的 Apache-2.0 不能自动证明这一份厂商 liborbbec.so 及修改版 libOpenNI2.so 的再分发许可。这里如实保留用户已集成的运行库，供当前工程打包与本机安装验证，没有替换或重新下载驱动；**对外或商业再分发前，需要从 Orbbec 取得覆盖这些二进制及相应版本的分发条款/授权。当前不能把整个 DEB 宣称为已完成全部第三方再分发授权审查的公开发行物。**

已核查的厂商入口：https://github.com/orbbec/OpenNI_SDK 。本项目没有擅自将缺失条款的二进制重新标记为 MIT/Apache。
