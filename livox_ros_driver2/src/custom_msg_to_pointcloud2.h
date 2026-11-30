#ifndef LIVOX_ROS_DRIVER2_CUSTOM_MSG_TO_POINTCLOUD2_H_
#define LIVOX_ROS_DRIVER2_CUSTOM_MSG_TO_POINTCLOUD2_H_

#include <cmath>

#include <livox_ros_driver2/CustomMsg.h>
#include <sensor_msgs/PointCloud2.h>
#include <sensor_msgs/point_cloud2_iterator.h>

namespace livox_ros {

// Display-only XYZI cloud. Algorithms keep using the original CustomMsg.
inline sensor_msgs::PointCloud2 CustomMsgToPointCloud2(
    const livox_ros_driver2::CustomMsg& message) {
  sensor_msgs::PointCloud2 cloud;
  cloud.header = message.header;
  cloud.height = 1;
  cloud.is_bigendian = false;
  cloud.is_dense = true;
  sensor_msgs::PointCloud2Modifier modifier(cloud);
  modifier.setPointCloud2Fields(
      4, "x", 1, sensor_msgs::PointField::FLOAT32,
      "y", 1, sensor_msgs::PointField::FLOAT32,
      "z", 1, sensor_msgs::PointField::FLOAT32,
      "intensity", 1, sensor_msgs::PointField::FLOAT32);
  // Use the actual array length, so malformed point_num cannot overrun it.
  modifier.resize(message.points.size());
  if (message.points.empty()) {
    return cloud;
  }

  sensor_msgs::PointCloud2Iterator<float> x(cloud, "x");
  sensor_msgs::PointCloud2Iterator<float> y(cloud, "y");
  sensor_msgs::PointCloud2Iterator<float> z(cloud, "z");
  sensor_msgs::PointCloud2Iterator<float> intensity(cloud, "intensity");
  for (const auto& point : message.points) {
    *x = point.x;
    *y = point.y;
    *z = point.z;
    *intensity = point.reflectivity;
    if (!std::isfinite(point.x) || !std::isfinite(point.y) || !std::isfinite(point.z)) {
      cloud.is_dense = false;
    }
    ++x;
    ++y;
    ++z;
    ++intensity;
  }
  return cloud;
}

}  // namespace livox_ros

#endif  // LIVOX_ROS_DRIVER2_CUSTOM_MSG_TO_POINTCLOUD2_H_
