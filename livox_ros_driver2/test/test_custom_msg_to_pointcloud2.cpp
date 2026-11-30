#include <cmath>
#include <limits>

#include <gtest/gtest.h>
#include <sensor_msgs/point_cloud2_iterator.h>

#include "custom_msg_to_pointcloud2.h"

TEST(CustomMsgToPointCloud2, PreservesHeaderCoordinatesAndReflectivity) {
  livox_ros_driver2::CustomMsg input;
  input.header.seq = 42;
  input.header.stamp = ros::Time(123, 456789);
  input.header.frame_id = "test_livox_frame";
  input.point_num = 2;
  input.points.resize(2);
  input.points[0].x = 1.25f;
  input.points[0].y = -2.5f;
  input.points[0].z = 3.75f;
  input.points[0].reflectivity = 255;
  input.points[1].x = -4.0f;
  input.points[1].y = 5.0f;
  input.points[1].z = 6.0f;
  input.points[1].reflectivity = 17;

  const auto cloud = livox_ros::CustomMsgToPointCloud2(input);
  EXPECT_EQ(cloud.header, input.header);
  EXPECT_EQ(cloud.height, 1u);
  EXPECT_EQ(cloud.width, 2u);
  EXPECT_TRUE(cloud.is_dense);
  EXPECT_EQ(cloud.point_step, 16u);
  EXPECT_EQ(cloud.row_step, 32u);
  ASSERT_EQ(cloud.data.size(), 32u);
  sensor_msgs::PointCloud2ConstIterator<float> x(cloud, "x");
  sensor_msgs::PointCloud2ConstIterator<float> y(cloud, "y");
  sensor_msgs::PointCloud2ConstIterator<float> z(cloud, "z");
  sensor_msgs::PointCloud2ConstIterator<float> intensity(cloud, "intensity");
  EXPECT_FLOAT_EQ(*x, 1.25f);
  EXPECT_FLOAT_EQ(*y, -2.5f);
  EXPECT_FLOAT_EQ(*z, 3.75f);
  EXPECT_FLOAT_EQ(*intensity, 255.0f);
  ++x; ++y; ++z; ++intensity;
  EXPECT_FLOAT_EQ(*x, -4.0f);
  EXPECT_FLOAT_EQ(*y, 5.0f);
  EXPECT_FLOAT_EQ(*z, 6.0f);
  EXPECT_FLOAT_EQ(*intensity, 17.0f);
}

TEST(CustomMsgToPointCloud2, EmptyCloudHasValidLayout) {
  livox_ros_driver2::CustomMsg input;
  input.header.frame_id = "livox_frame";
  const auto cloud = livox_ros::CustomMsgToPointCloud2(input);
  EXPECT_EQ(cloud.header, input.header);
  EXPECT_EQ(cloud.height, 1u);
  EXPECT_EQ(cloud.width, 0u);
  EXPECT_EQ(cloud.row_step, 0u);
  EXPECT_TRUE(cloud.data.empty());
  EXPECT_EQ(cloud.fields.size(), 4u);
}

TEST(CustomMsgToPointCloud2, UsesActualPointArrayWhenCountIsInconsistent) {
  livox_ros_driver2::CustomMsg input;
  input.points.resize(1);
  input.points[0].x = 7.0f;
  for (const auto count : {0u, 100u}) {
    input.point_num = count;
    const auto cloud = livox_ros::CustomMsgToPointCloud2(input);
    EXPECT_EQ(cloud.width, 1u);
    EXPECT_EQ(cloud.data.size(), cloud.point_step);
    EXPECT_FLOAT_EQ(*sensor_msgs::PointCloud2ConstIterator<float>(cloud, "x"), 7.0f);
  }
}

TEST(CustomMsgToPointCloud2, NonFiniteCoordinateMarksCloudNotDense) {
  livox_ros_driver2::CustomMsg input;
  input.point_num = 1;
  input.points.resize(1);
  for (int axis = 0; axis < 3; ++axis) {
    input.points[0].x = axis == 0 ? std::numeric_limits<float>::quiet_NaN() : 0;
    input.points[0].y = axis == 1 ? std::numeric_limits<float>::infinity() : 0;
    input.points[0].z = axis == 2 ? -std::numeric_limits<float>::infinity() : 0;
    const auto cloud = livox_ros::CustomMsgToPointCloud2(input);
    EXPECT_EQ(cloud.width, 1u);
    EXPECT_FALSE(cloud.is_dense);
  }
}

int main(int argc, char** argv) {
  ::testing::InitGoogleTest(&argc, argv);
  return RUN_ALL_TESTS();
}
