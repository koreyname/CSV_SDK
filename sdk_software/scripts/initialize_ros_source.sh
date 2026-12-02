#!/usr/bin/env bash
# Explicit administrator bootstrap; never called by the GUI or package hooks.
set -euo pipefail
source /etc/os-release
[[ "$ID" == ubuntu && "$VERSION_ID" == 20.04 && "$(dpkg --print-architecture)" == amd64 ]] || {
  echo '仅用于 Ubuntu 20.04 amd64'; exit 1;
}
if (( EUID != 0 )); then
  echo '此脚本需要管理员安装 APT 密钥和 ROS 软件源，请执行 sudo bash scripts/initialize_ros_source.sh。' >&2
  exit 1
fi
for SDK_TOOL in curl gpg; do
  command -v "$SDK_TOOL" >/dev/null || { echo '请先安装 ca-certificates curl gnupg'; exit 1; }
done
SDK_APT_TMP="$(mktemp -d)"
trap 'rm -rf -- "$SDK_APT_TMP"' EXIT
curl --fail --location --connect-timeout 15 --max-time 60 \
  https://raw.githubusercontent.com/ros/rosdistro/master/ros.asc -o "$SDK_APT_TMP/ros.asc"
SDK_FINGERPRINT="$(gpg --show-keys --with-colons "$SDK_APT_TMP/ros.asc" | awk -F: '$1=="fpr" {print $10; exit}')"
[[ "$SDK_FINGERPRINT" == C1CF6E31E6BADE8868B172B4F42ED6FBAB17C654 ]] || {
  echo 'ROS 官方公钥指纹与本版本记录不符，停止。请按官方 ROS 软件源说明核实密钥变更。'; exit 1;
}
gpg --batch --yes --dearmor -o "$SDK_APT_TMP/ros.gpg" "$SDK_APT_TMP/ros.asc"
install -m 644 "$SDK_APT_TMP/ros.gpg" /usr/share/keyrings/korey-ros-sdk-archive.gpg
echo 'deb [arch=amd64 signed-by=/usr/share/keyrings/korey-ros-sdk-archive.gpg] http://packages.ros.org/ros/ubuntu focal main' \
  > /etc/apt/sources.list.d/korey-ros-sdk.list
echo 'ROS 源已写入。请确认 Ubuntu main/universe 软件源可用，再执行 sudo apt update 与 DEB 安装命令。'
