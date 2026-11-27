cmake_minimum_required(VERSION 3.0.2)
project(sensor_bringup)

find_package(catkin REQUIRED)
catkin_package()

# 本包只负责组合启动现有驱动，无需编译额外节点。
install(DIRECTORY launch/
  DESTINATION ${CATKIN_PACKAGE_SHARE_DESTINATION}/launch
)
