// 无硬件集成检查：将样本送入真实 Livox 队列并订阅驱动实际发布的 IMU 消息。
#include <cmath>
#include <iostream>
#include <string>
#include "driver_node.h"
#include "lddc.h"
#include "lds.h"

int main(int argc, char** argv) {
  ros::init(argc, argv, "check_imu_frame", ros::init_options::AnonymousName);
  const bool configured = argc > 1;
  const std::string expected = configured ? argv[1] : "livox_frame";
  if (configured) ros::param::set("imu_frame_id", expected);
  else ros::param::del("imu_frame_id");

  // 这些测试对象由本次短时进程持有；不启动任何 SDK 或硬件接收线程。
  auto* node = new livox_ros::DriverNode;
  auto* source = new livox_ros::Lds(10.0, 0);
  std::string lidar_frame = "livox_frame";
  auto* distributor = new livox_ros::Lddc(0, 0, 0, 0, 10.0, lidar_frame, false, false);
  distributor->SetRosNode(node);
  distributor->RegisterLds(source);
  source->lidar_count_ = 1;
  source->lidars_[0].connect_state = livox_ros::kConnectStateSampling;

  sensor_msgs::Imu::ConstPtr received;
  auto subscriber = node->subscribe<sensor_msgs::Imu>("livox/imu", 1,
      [&](const sensor_msgs::Imu::ConstPtr& message) { received = message; });
  livox_ros::ImuData sample{};
  sample.time_stamp = 1234567890;
  sample.gyro_x = 1.25f;
  sample.gyro_y = -2.5f;
  sample.gyro_z = 3.75f;
  sample.acc_x = 0.125f;
  sample.acc_y = -0.25f;
  sample.acc_z = 1.0f;
  const auto deadline = ros::WallTime::now() + ros::WallDuration(5.0);
  while (!received && ros::WallTime::now() < deadline) {
    source->lidars_[0].imu_data.Push(&sample);
    source->imu_semaphore_.Signal();
    distributor->DistributeImuData();
    ros::spinOnce();
    ros::WallDuration(0.02).sleep();
  }
  if (!received) {
    std::cerr << "FAIL: no IMU message received\n";
    return 2;
  }
  if (received->header.frame_id != expected) {
    std::cerr << "FAIL: expected frame_id=" << expected
              << ", received=" << received->header.frame_id << '\n';
    return 1;
  }
  const auto& w = received->angular_velocity;
  const auto& a = received->linear_acceleration;
  if (w.x != 1.25 || w.y != -2.5 || w.z != 3.75 ||
      a.x != 0.125 || a.y != -0.25 || a.z != 1.0 ||
      std::abs(received->header.stamp.toSec() - 1.234567890) > 1e-9) {
    std::cerr << "FAIL: IMU values or timestamp changed\n";
    return 1;
  }
  std::cout << "PASS: frame_id=" << expected << "; values and timestamp preserved\n";
  ros::shutdown();
  return 0;
}
