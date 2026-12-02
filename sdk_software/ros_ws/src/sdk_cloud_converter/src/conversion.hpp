// Adapted from ROS_SDK/livox_ros_driver2/src/custom_msg_to_pointcloud2.h.
// Copyright (c) Livox. MIT; see packaging/licenses/livox-driver.txt.
#pragma once
#include <cmath>
#include <livox_ros_driver2/CustomMsg.h>
#include <sensor_msgs/point_cloud2_iterator.h>

namespace korey_sdk {
inline sensor_msgs::PointCloud2 convert(const livox_ros_driver2::CustomMsg& source) {
  sensor_msgs::PointCloud2 result;
  result.header = source.header;
  result.height = 1;
  result.is_bigendian = false;  // Supported deployment architecture: x86_64.
  result.is_dense = true;
  sensor_msgs::PointCloud2Modifier fields(result);
  fields.setPointCloud2Fields(4, "x", 1, sensor_msgs::PointField::FLOAT32,
      "y", 1, sensor_msgs::PointField::FLOAT32,
      "z", 1, sensor_msgs::PointField::FLOAT32,
      "intensity", 1, sensor_msgs::PointField::FLOAT32);
  // Never trust point_num as an array bound. Empty clouds still have a valid schema.
  fields.resize(source.points.size());
  if (source.points.empty()) return result;
  sensor_msgs::PointCloud2Iterator<float> x(result, "x"), y(result, "y"),
      z(result, "z"), intensity(result, "intensity");
  for (const auto& point : source.points) {
    *x = point.x; *y = point.y; *z = point.z;
    *intensity = static_cast<float>(point.reflectivity);
    if (!std::isfinite(point.x) || !std::isfinite(point.y) || !std::isfinite(point.z))
      result.is_dense = false;
    ++x; ++y; ++z; ++intensity;
  }
  return result;
}
}
