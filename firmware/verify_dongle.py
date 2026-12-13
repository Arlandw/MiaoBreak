"""Verify the Enhanced XIAO and both satellite builds, offline."""
import argparse
from hashlib import sha256
from pathlib import Path
from verify import check, verify, package_output

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--check-only", action="store_true")
args = parser.parse_args()
images, maps = {}, set()
for name, role in (("left", "satellite"), ("right", "satellite-right"), ("xiao", "receiver")):
    root = Path("dongle-" + name)
    receiver = role == "receiver"
    raw, matrix = verify(root, role, "enhanced" if receiver else "stock")
    maps.add(matrix)
    config = (root / "zephyr/.config").read_text().splitlines()
    symbols = (root / "zephyr/zmk.map").read_text()
    check(("CONFIG_USB_HID_DEVICE_COUNT=2" in config) == receiver, "USB HID interfaces")
    check(("hatsu_apply" in symbols) == receiver, "Companion settings owner")
    check(("hatsu_sleep_select" in symbols) != receiver, "Satellite sleep commands")
    if receiver:
        check('CONFIG_USB_DEVICE_PRODUCT="Hatsu Receiver"' in config, "USB product")
        check("second_level" in symbols, "Missing second battery")
    else:
        check("HATSU_GAUGE_WAKE=1" in (root / "build.ninja").read_text(), "Gauge wake")
    images[root.name + ".uf2"] = raw
check(len(maps) == 1, "Mismatched physical layouts")
manifest = "".join(f"{sha256(raw).hexdigest()}  {name}\n" for name, raw in images.items())
if not args.check_only:
    package_output(Path("dongle-preview"), images, manifest)
print(manifest)
