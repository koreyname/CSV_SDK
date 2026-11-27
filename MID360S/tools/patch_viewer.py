#!/usr/bin/env python3
"""Version-guarded workaround for Viewer 2.5.5's blocking host-IP notice.

The SDK receive callback opens an informational modal after setting point/IMU
destinations. Waiting on that modal prevents status/ACK processing and loses
the device. Skip ONLY that modal and its temporary result destructor. Keep
the input destructor, once flag, network writes, and all other dialogs.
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
ADDRESS = 0x2ff63bd
EXPECTED = bytes.fromhex("e8 ee d9 e7 ff")
REPLACEMENT = bytes.fromhex("e9 0c 00 00 00")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    original = (BACKUP if BACKUP.exists() else TARGET).read_bytes()
    if sha(original) != ORIGINAL_SHA256:
        raise SystemExit("Unsupported Viewer build; no files changed")
    header = struct.unpack_from("<16sHHIQQQIHHHHHH", original)
    offset = None
    for number in range(header[10]):
        program = struct.unpack_from("<IIQQQQQQ", original, header[5] + number * header[9])
        if program[0] == 1 and program[3] <= ADDRESS < program[3] + program[5]:
            offset = program[2] + ADDRESS - program[3]
            break
    if offset is None or original[offset:offset+5] != EXPECTED:
        raise SystemExit("Instruction guard failed; no files changed")
    patched = bytearray(original)
    patched[offset:offset+5] = REPLACEMENT
    current = TARGET.read_bytes()
    if current != original and current != patched:
        raise SystemExit("Viewer contains other changes; no files changed")
    if not BACKUP.exists():
        shutil.copy2(TARGET, BACKUP)
    if current == original:
        with TARGET.open("r+b") as executable:
            executable.seek(offset)
            executable.write(REPLACEMENT)
    manifest = {"reason": "prevent host-IP informational modal from blocking SDK receive callback",
                "original_sha256": ORIGINAL_SHA256, "patched_sha256": sha(patched),
                "file_offset": hex(offset), "original_bytes": EXPECTED.hex(),
                "replacement_bytes": REPLACEMENT.hex(), "backup": str(BACKUP)}
    (ROOT / "logs/viewer-compatibility.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print("Viewer host-IP informational notice compatibility applied; original backup retained")


if __name__ == "__main__":
    main()
