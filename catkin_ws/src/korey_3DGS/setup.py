#!/usr/bin/env python3
# Project: korey_3DGS | Author: korey | Created: 2026-11-30 | Version: 1.0.0
# Description: Catkin Python 模块安装入口。
from distutils.core import setup
from catkin_pkg.python_setup import generate_distutils_setup
setup(**generate_distutils_setup(packages=['korey_3dgs'], package_dir={'': 'src'}))
