#!/usr/bin/env python3
"""Version-guarded workarounds for two Viewer 2.5.5 startup defects.

The SDK receive callback opens an informational modal after setting point/IMU
destinations. Waiting on that modal prevents status/ACK processing and loses
the device. Skip ONLY that modal and its temporary result destructor. Keep
the input destructor, once flag, network writes, and all other dialogs.

The point and IMU host-IP commands also share one heap-allocated FString
label. Their common ACK callback copies and deletes that label, so the
second ACK accesses freed memory. Pass NULL as the IMU command's optional
label; the point callback remains its sole owner. Both network commands,
ACK callbacks and status/error handling are preserved.
"""
import hashlib
import json
from pathlib import Path
import shutil
import struct

ROOT = Path(__file__).resolve().parent.parent
TARGET = ROOT / "Viewer/LivoxViewer2/Binaries/Linux/LivoxViewer2"
BACKUP = TARGET.with_name(TARGET.name + ".vendor-original")
ORIGINAL_SHA256 = "ffe31780bdb18b4116119a8206add843a400cb0bae8186acf274a85f1b5f5b20"
PATCHES = [
    (0x2ff63bd, bytes.fromhex("e8 ee d9 e7 ff"), bytes.fromhex("e9 0c 00 00 00"),
     "skip blocking host-IP informational modal and its result destructor"),
    # mov rcx,[rbp-0x3780] -> xor ecx,ecx; nop x5, immediately before
    # SetLivoxLidarImuDataHostIPCfg. Do not change the point command's label.
    (0x2ff6053, bytes.fromhex("48 8b 8d 80 c8 ff ff"),
     bytes.fromhex("31 c9 90 90 90 90 90"),
     "prevent point and IMU ACK callbacks from deleting the same label twice"),
]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    original = (BACKUP if BACKUP.exists() else TARGET).read_bytes()
    if sha(original) != ORIGINAL_SHA256:
        raise SystemExit("Unsupported Viewer build; no files changed")
    header = struct.unpack_from("<16sHHIQQQIHHHHHH", original)
    patched = bytearray(original)
    accepted = {ORIGINAL_SHA256}
    changes = []
    for address, expected, replacement, reason in PATCHES:
        offset = None
        for number in range(header[10]):
            program = struct.unpack_from("<IIQQQQQQ", original, header[5] + number * header[9])
            if program[0] == 1 and program[3] <= address < program[3] + program[5]:
                offset = program[2] + address - program[3]
                break
        if offset is None or original[offset:offset+len(expected)] != expected:
            raise SystemExit("Instruction guard failed; no files changed")
        patched[offset:offset+len(expected)] = replacement
        accepted.add(sha(patched))  # Also allow upgrading the earlier modal-only fix.
        changes.append({"reason": reason, "address": hex(address), "file_offset": hex(offset),
                        "original_bytes": expected.hex(), "replacement_bytes": replacement.hex()})
    current = TARGET.read_bytes()
    if sha(current) not in accepted:
        raise SystemExit("Viewer contains other changes; no files changed")
    if not BACKUP.exists():
        shutil.copy2(TARGET, BACKUP)
    if current != patched:
        with TARGET.open("r+b") as executable:
            for change in changes:
                executable.seek(int(change["file_offset"], 16))
                executable.write(bytes.fromhex(change["replacement_bytes"]))
    manifest = {"reason": "fix Viewer host-IP modal blocking and network ACK label double free",
                "original_sha256": ORIGINAL_SHA256, "patched_sha256": sha(patched),
                "patches": changes, "backup": str(BACKUP)}
    (ROOT / "logs/viewer-compatibility.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print("Viewer startup compatibility applied (host-IP notice and ACK label ownership); original backup retained")


if __name__ == "__main__":
    main()
