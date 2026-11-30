# MID360S CustomMsg 的 RViz 显示

用户已要求实现先前提出的独立转换节点，并明确 `xfer_format=0` 不转换。

- `xfer_format=1`：保留 `/livox/lidar` 的 CustomMsg，额外发布
  `/livox/lidar_points` 的 PointCloud2，供 RViz 显示。
- `xfer_format=0`：不启动转换节点，RViz 直接使用 `/livox/lidar`。
- 关闭雷达时不启动转换节点。保留用户已修改的默认格式 `1`。
- 覆盖联合启动和 `mid360s.launch`。随驱动启动的 RViz 自动选择对应话题。
- 转换保留 header、XYZ，reflectivity 映射为 FLOAT32 intensity。
  逐点时间、tag、line 仍在原 CustomMsg 中供算法使用。

## 实现选择

使用独立 C++ ROS1 节点，在 livox_ros_driver2 中构建和安装；无需新依赖。
比 Python 逐点转换更适合连续点云；比修改驱动同时发布两种格式更容易隔离，
不改变驱动现有发布逻辑。只在有输出订阅者时转换，队列长度为 1。

## 验证

真实消息转换测试覆盖 header、XYZ、反射强度、空点云、计数不一致和非有限坐标；
解析真实 launch 验证条件启动及 RViz 话题；独立 ROS master 上用合成消息
验证端到端发布，不停止用户设备或连接雷达。
