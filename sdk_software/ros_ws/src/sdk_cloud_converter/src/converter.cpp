#include <ros/ros.h>
#include "conversion.hpp"

int main(int argc, char** argv) {
  ros::init(argc, argv, "sdk_custommsg_to_pointcloud2");
  ros::NodeHandle node, parameters("~");
  std::string input, output;
  parameters.param<std::string>("input_topic", input, "/livox/lidar");
  parameters.param<std::string>("output_topic", output, "/sdk/lidar/pointcloud2");
  if (node.resolveName(input) == node.resolveName(output)) {
    ROS_FATAL("Input and output topics must differ; refusing to overwrite the source");
    return 2;
  }
  ros::AdvertiseOptions options;
  options.init<sensor_msgs::PointCloud2>(output, 1);
  options.has_header = false;  // Preserve sequence as well as stamp and frame_id.
  auto publisher = node.advertise(options);
  auto subscriber = node.subscribe<livox_ros_driver2::CustomMsg>(input, 1,
      [&publisher](const livox_ros_driver2::CustomMsg::ConstPtr& msg) {
        if (publisher.getNumSubscribers()) publisher.publish(korey_sdk::convert(*msg));
      }, ros::VoidConstPtr(), ros::TransportHints().tcpNoDelay());
  ROS_INFO("Visualization XYZI: %s -> %s. Source data and timestamps are unchanged.",
      subscriber.getTopic().c_str(), publisher.getTopic().c_str());
  ros::spin();
}
