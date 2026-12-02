#include <gtest/gtest.h>
#include <limits>
#include "conversion.hpp"

TEST(Conversion, PreservesPayloadAndMetadata) {
  livox_ros_driver2::CustomMsg msg;
  msg.header.seq = 87; msg.header.stamp = ros::Time(100, 123456789);
  msg.header.frame_id = "actual_frame";
  msg.point_num = 999;  // Corrupt count must never cause an overread.
  livox_ros_driver2::CustomPoint p;
  p.x=1.25; p.y=-2; p.z=3; p.reflectivity=254;
  msg.points.push_back(p);
  auto cloud = korey_sdk::convert(msg);
  EXPECT_EQ(cloud.header, msg.header);
  EXPECT_EQ(cloud.width, 1u); EXPECT_EQ(cloud.height, 1u);
  EXPECT_EQ(cloud.point_step, 16u); EXPECT_EQ(cloud.row_step, 16u);
  ASSERT_EQ(cloud.fields.size(), 4u);
  sensor_msgs::PointCloud2ConstIterator<float> x(cloud,"x"), y(cloud,"y"),
      z(cloud,"z"), i(cloud,"intensity");
  EXPECT_FLOAT_EQ(*x,1.25); EXPECT_FLOAT_EQ(*y,-2); EXPECT_FLOAT_EQ(*z,3);
  EXPECT_FLOAT_EQ(*i,254); EXPECT_TRUE(cloud.is_dense);
  EXPECT_EQ(msg.point_num,999u); EXPECT_EQ(msg.points[0].reflectivity,254);
}
TEST(Conversion, EmptyAndNonfinite) {
  livox_ros_driver2::CustomMsg msg;
  auto empty = korey_sdk::convert(msg);
  EXPECT_EQ(empty.width,0u); EXPECT_EQ(empty.height,1u);
  EXPECT_EQ(empty.row_step,0u); EXPECT_TRUE(empty.data.empty());
  EXPECT_EQ(empty.point_step,16u);
  livox_ros_driver2::CustomPoint p;
  p.x=std::numeric_limits<float>::quiet_NaN(); p.y=1; p.z=2;
  msg.points.push_back(p);
  auto cloud=korey_sdk::convert(msg);
  EXPECT_FALSE(cloud.is_dense);
  sensor_msgs::PointCloud2ConstIterator<float> x(cloud,"x");
  EXPECT_TRUE(std::isnan(*x));
}

int main(int argc, char** argv) {
  testing::InitGoogleTest(&argc, argv);
  return RUN_ALL_TESTS();
}
