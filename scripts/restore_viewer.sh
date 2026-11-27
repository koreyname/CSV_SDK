#!/usr/bin/env bash
# 用版本固定、SHA256 校验的原版归档恢复可选 Viewer，不依赖临时下载链接。
set -eo pipefail
ROS_SDK_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
viewer="$ROS_SDK_ROOT/MID360S/Viewer"
binary="$viewer/LivoxViewer2/Binaries/Linux/LivoxViewer2"
if [ ! -f "$binary" ]; then
  if [ -e "$viewer" ]; then
    printf 'Viewer 目录存在但不完整，请先检查，脚本不会覆盖：%s\n' "$viewer" >&2
    exit 1
  fi
  (cd "$ROS_SDK_ROOT/vendor_assets" && sha256sum -c SHA256SUMS)
  restore_dir="$(mktemp -d "$ROS_SDK_ROOT/MID360S/.viewer-restore.XXXXXX")"
  trap 'rm -rf -- "$restore_dir"' EXIT
  unzip -q "$ROS_SDK_ROOT/vendor_assets/LivoxViewer_2.5.5_Ubuntu.zip" -d "$restore_dir"
  mv "$restore_dir/LivoxViewer_2.5.5_Ubuntu" "$viewer"
fi
mkdir -p "$ROS_SDK_ROOT/MID360S/logs"
chmod +x "$binary"
/usr/bin/python3 "$ROS_SDK_ROOT/MID360S/tools/patch_viewer.py"
# .desktop 中的绝对路径在每台主机生成，生成文件不提交 Git。
printf '[Desktop Entry]\nType=Application\nName=Livox Viewer 2 (ROS_SDK)\nExec="%s/start_mid360s_viewer.sh"\nPath=%s\nIcon=applications-science\nTerminal=false\nCategories=Science;\n' \
  "$ROS_SDK_ROOT" "$ROS_SDK_ROOT" > "$ROS_SDK_ROOT/MID360S/LivoxViewer2.desktop"
printf 'Viewer 已恢复：%s\n' "$viewer"
