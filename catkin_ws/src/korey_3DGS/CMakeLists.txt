# Project: korey_3DGS | Author: korey | Created: 2026-11-30 | Version: 1.0.0
# Description: Catkin 安装、Python 模块及配置资源。
cmake_minimum_required(VERSION 3.0.2)
project(korey_3dgs)
find_package(catkin REQUIRED)
catkin_python_setup()
catkin_package()
catkin_install_python(PROGRAMS
  scripts/start_reconstruction.py scripts/extrinsic_tf.py scripts/check_system.py
  scripts/export_cloud.py scripts/stamp_relay.py scripts/bag_play.py scripts/rgbd_lidar_sync.py
  DESTINATION ${CATKIN_PACKAGE_BIN_DESTINATION})
install(DIRECTORY launch config rviz docs DESTINATION ${CATKIN_PACKAGE_SHARE_DESTINATION})
install(FILES README.md LICENSE DESTINATION ${CATKIN_PACKAGE_SHARE_DESTINATION})
if(CATKIN_ENABLE_TESTING)
  catkin_add_nosetests(tests)
endif()
