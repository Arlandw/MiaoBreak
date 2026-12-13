"""Read-only Hatsu timing diagnostics. Run with both halves on the radio build."""
import struct
import time

import hid
import device


def decode(raw):
    if len(raw) != 16 or raw[:4] != b"\x03HR\x01":
        raise ValueError("Radio diagnostics unavailable")
    left, skips, right, peer_skips = struct.unpack_from("<IHIH", raw, 4)
    return (left, skips), None if right == 0xffffffff else (right, peer_skips)


def read(path):
    dev = hid.device()
    try:
        dev.open_path(path)
        return decode(bytes(dev.get_feature_report(3, 16)))
    finally:
        dev.close()


if __name__ == "__main__":
    path = device.discover()[2]
    if not path:
        raise SystemExit("Connect Hatsu Left over USB.")
    print("Each pair shows uptime in seconds and late radio events since boot.")
    for _ in range(6):
        left, right = read(path)
        print("Left", left, "Right", right or "waiting for a fresh sample", flush=True)
        time.sleep(1.1)
