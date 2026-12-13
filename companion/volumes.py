"""Read-only USB ancestry checks for mounted Hatsu bootloaders on Unix."""
import json
import os
from pathlib import Path
import plistlib
import re
import subprocess


def run(*args):
    env = os.environ.copy()
    # Do not load PyInstaller's bundled libraries into OS utilities.
    for key in ("LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH", "DYLD_FALLBACK_LIBRARY_PATH"):
        env.pop(key, None)
    return subprocess.run(args, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          env=env, timeout=15).stdout


def one(items):
    if len(items) != 1:
        raise ValueError("Connect exactly one Hatsu bootloader and mount AM_HATSU, then scan again.")
    return items[0]


def validated(path, serial, device):
    path = Path(path)
    if not re.fullmatch(r"[0-9a-fA-F]{16}", serial or ""):
        raise ValueError("Missing or invalid Hatsu USB serial.")
    if (not path.is_absolute() or path == Path("/") or path.resolve(strict=True) != path
            or not path.is_mount() or path.stat().st_dev != device
            or not os.access(path, os.W_OK) or os.statvfs(path).f_flag & os.ST_RDONLY):
        raise ValueError("USB disk and mount point do not match.")
    return path, serial.upper(), device


def linux(sysfs=Path("/sys")):
    def attr(node, name):
        return (node / name).read_text().strip().lower()

    candidates = []
    for node in (sysfs / "bus/usb/devices").glob("*/idVendor"):
        if attr(node.parent, "idVendor") == "23a4" and attr(node.parent, "idProduct") == "00b7":
            candidates.append(node.parent.resolve(strict=True))
    usb = one(candidates)
    blocks = json.loads(run("/usr/bin/lsblk", "--json", "--list", "--output",
                            "MAJ:MIN,LABEL,FSTYPE,MOUNTPOINTS,RO"))["blockdevices"]
    disk = one([d for d in blocks if d["label"] == "AM_HATSU"])
    number = disk["maj:min"]
    if (not re.fullmatch(r"\d+:\d+", number) or disk["fstype"] != "vfat" or disk["ro"]
            or usb not in (sysfs / "dev/block" / number).resolve(strict=True).parents):
        raise ValueError("AM_HATSU does not match the writable USB bootloader disk.")
    mount = one([m for m in disk["mountpoints"] if m])
    return validated(mount, attr(usb, "serial"), os.makedev(*map(int, number.split(":"))))


def walk(nodes):
    for node in nodes:
        yield node
        yield from walk(node.get("IORegistryEntryChildren", []))


def macos():
    # Match only the device roots returned by ioreg. Child interfaces can repeat the same VID and PID.
    raw = run("/usr/sbin/ioreg", "-a", "-r", "-c", "IOUSBHostDevice", "-l")
    trees = plistlib.loads(raw) if raw.strip() else []
    devices = {n["IORegistryEntryID"]: n for n in trees
               if n.get("idVendor") == 0x23a4 and n.get("idProduct") == 0x00b7}
    usb = one(list(devices.values()))
    names = {n["BSD Name"] for n in walk([usb]) if "BSD Name" in n}
    matches = []
    for name in names:
        if not re.fullmatch(r"disk\d+(?:s\d+)?", name):
            continue
        info = plistlib.loads(run("/usr/sbin/diskutil", "info", "-plist", "/dev/" + name))
        if info.get("VolumeName") == "AM_HATSU" and info.get("MountPoint"):
            matches.append((name, info))
    name, info = one(matches)
    if (info.get("DeviceIdentifier") != name or info.get("Internal") is not False
            or info.get("FilesystemType") != "msdos"):
        raise ValueError("Expected an external writable Hatsu FAT volume.")
    return validated(info["MountPoint"], usb.get("USB Serial Number"),
                     os.stat("/dev/" + name).st_rdev)
