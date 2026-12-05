#!/usr/bin/env bash
set -euo pipefail

HP60C_WORKSPACE_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
if [[ "$EUID" -ne 0 ]]; then
    echo "Administrator privileges are required to install the HP60C USB rule." >&2
    echo "Run: sudo bash \"$HP60C_WORKSPACE_DIR/install_hp60c_udev.sh\"" >&2
    exit 1
fi
if ! getent group plugdev >/dev/null; then
    echo "The plugdev group is missing; no changes were made." >&2
    exit 1
fi

install -m 0644 "$HP60C_WORKSPACE_DIR/src/ascamera/scripts/70-hp60c.rules" \
    /etc/udev/rules.d/70-hp60c.rules
udevadm control --reload-rules
udevadm trigger --action=change --subsystem-match=usb \
    --attr-match=idVendor=3482 --attr-match=idProduct=6723
udevadm settle --timeout=10
echo "HP60C USB rule installed. Restart the camera node to retry opening it."
