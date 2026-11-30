#include <ros/ros.h>

#include "custom_msg_to_pointcloud2.h"

int main(int argc, char** argv) {
  ros::init(argc, argv, "livox_custom_to_pointcloud2");
  ros::NodeHandle node;
  ros::AdvertiseOptions options;
  options.init<sensor_msgs::PointCloud2>("livox/lidar_points", 1);
  // Forward the original sequence number instead of assigning a second sequence.
  options.has_header = false;
  auto publisher = node.advertise(options);
  auto subscriber = node.subscribe<livox_ros_driver2::CustomMsg>(
      "livox/lidar", 1,
      [&publisher](const livox_ros_driver2::CustomMsg::ConstPtr& message) {
        if (publisher.getNumSubscribers() != 0) {
          publisher.publish(livox_ros::CustomMsgToPointCloud2(*message));
        }
      });
  ROS_INFO("RViz cloud: %s -> %s (PointCloud2, XYZI)",
           subscriber.getTopic().c_str(), publisher.getTopic().c_str());
  ros::spin();
  return 0;
}
