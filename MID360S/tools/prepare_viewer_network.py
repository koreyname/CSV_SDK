#!/usr/bin/env python3
"""Set the MID-360S status destination to the port used by Viewer 2.5.5.

The SDK JSON examples use 56201; this Viewer listens for status on 56000.
SDK initialization applies the network configuration automatically. No
work-mode, rotation-speed, firmware, or lidar IP commands are issued here.
"""
import argparse
import ctypes
from pathlib import Path
import sys
import threading

root = Path(__file__).resolve().parent.parent
sdk = ctypes.CDLL(str(root / "sdk_install/lib/liblivox_lidar_sdk_shared.so"))
sdk.LivoxLidarSdkInit.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_void_p]
sdk.LivoxLidarSdkInit.restype = ctypes.c_bool
sdk.LivoxLidarSdkUninit.argtypes = []
sdk.LivoxLidarSdkUninit.restype = None


class LidarInfo(ctypes.Structure):
    _pack_ = 1
    _fields_ = [("dev_type", ctypes.c_uint8), ("sn", ctypes.c_char * 16),
                ("lidar_ip", ctypes.c_char * 16)]


InfoCallback = ctypes.CFUNCTYPE(None, ctypes.c_uint32,
                               ctypes.POINTER(LidarInfo), ctypes.c_void_p)
sdk.SetLivoxLidarInfoChangeCallback.argtypes = [InfoCallback, ctypes.c_void_p]
sdk.SetLivoxLidarInfoChangeCallback.restype = None
confirmed = threading.Event()


@InfoCallback
def configured(handle, info, client_data):
    # SDK emits this callback only after the network configuration ACK.
    if info and info.contents.dev_type == 35:
        print("Viewer network confirmed for", info.contents.lidar_ip.decode(), flush=True)
        confirmed.set()


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--timeout", type=float, default=10.0)
args = parser.parse_args()
sdk.SetLivoxLidarInfoChangeCallback(configured, None)
config = root / "config/viewer_network_config.json"
if not sdk.LivoxLidarSdkInit(str(config).encode(), b"", None):
    raise SystemExit("Cannot initialize SDK for Viewer network preparation")
try:
    success = confirmed.wait(max(0, args.timeout))
finally:
    sdk.LivoxLidarSdkUninit()
if not success:
    print("Viewer network not confirmed: lidar may be offline or still booting", file=sys.stderr)
    raise SystemExit(1)
