"""Synthetic USB trees and disposable mount points only."""
import json
import os
from pathlib import Path
import plistlib
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

import device
import updater
import volumes


class Platforms(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.serial = "001122334455AABB"

    def test_mac_callout_and_unknown_interface(self):
        hid = dict(product_string=device.DIRECT, interface_number=-1, usage_page=0xff53,
                   usage=1, serial_number=self.serial, path=b"usb")
        ports = [SimpleNamespace(vid=device.VID, pid=device.PID, serial_number=self.serial.lower(),
                                 device="/dev/" + name) for name in ("tty.usbmodem1", "cu.usbmodem1")]
        with patch.object(device.sys, "platform", "darwin"), patch.object(
                device.hid, "enumerate", return_value=[hid]), patch.object(device, "comports", return_value=ports):
            self.assertEqual(device.controller(), (device.DIRECT, "/dev/cu.usbmodem1", b"usb"))
            hid["usage_page"] = 1
            self.assertIsNone(device.controller()[2])

    def test_mac_no_usb_roots(self):
        with patch.object(volumes, "run", return_value=b""), self.assertRaisesRegex(
                ValueError, "Connect exactly one"):
            volumes.macos()

    def test_mac_usb_ancestry(self):
        usb = {"idVendor": 0x23a4, "idProduct": 0xb7, "IORegistryEntryID": 15,
               "USB Serial Number": self.serial, "IORegistryEntryChildren": [{"BSD Name": "disk8s1"}]}
        # macOS repeats device IDs on child interfaces with distinct registry IDs.
        usb["IORegistryEntryChildren"] = [{
            "IOObjectClass": "IOUSBHostInterface", "idVendor": 0x23a4, "idProduct": 0xb7,
            "IORegistryEntryID": 17, "IORegistryEntryChildren": usb["IORegistryEntryChildren"],
        }]
        info = dict(VolumeName="AM_HATSU", DeviceIdentifier="disk8s1", MountPoint="/Volumes/AM_HATSU",
                    Internal=False, FilesystemType="msdos")
        with patch.object(volumes, "run", side_effect=[plistlib.dumps([usb]), plistlib.dumps(info)]), \
                patch.object(volumes.os, "stat", return_value=SimpleNamespace(st_rdev=42)), \
                patch.object(volumes, "validated") as validate:
            volumes.macos()
            validate.assert_called_once_with(info["MountPoint"], self.serial, 42)
        for tree in ([usb, dict(usb, IORegistryEntryID=16)], [dict(usb, idProduct=1)]):
            with patch.object(volumes, "run", return_value=plistlib.dumps(tree)), self.assertRaises(ValueError):
                volumes.macos()
        info["DeviceIdentifier"] = "disk9s1"
        with patch.object(volumes, "run", side_effect=[plistlib.dumps([usb]), plistlib.dumps(info)]), \
                self.assertRaises(ValueError):
            volumes.macos()

    @unittest.skipUnless(os.name == "posix", "Unix descriptor operations")
    def test_mounted_disk_changed_before_write(self):
        drive = updater.Drive(self.root, self.serial, self.root.stat().st_dev + 1)
        with self.assertRaises(ValueError):
            updater.output_file(drive)
        self.assertFalse((self.root / "HATSU.UF2").exists())
        drive = updater.Drive(self.root, self.serial, self.root.stat().st_dev)
        with updater.output_file(drive) as f:
            f.write(b"test")
        with self.assertRaises(FileExistsError):
            updater.output_file(drive)
        with self.assertRaises(ValueError):
            volumes.validated(self.root, self.serial, drive.device)

    @unittest.skipUnless(os.name == "posix", "Unix sysfs fixture")
    def test_linux_disk_identity(self):
        node = self.root / "bus/usb/devices/2-1"
        node.mkdir(parents=True)
        for name, value in (("idVendor", "23a4"), ("idProduct", "00b7"), ("serial", self.serial)):
            (node / name).write_text(value)
        link = self.root / "dev/block/8:1"
        link.parent.mkdir(parents=True)
        (node / "disk").mkdir()
        link.symlink_to(node / "disk")
        disk = {"label": "AM_HATSU", "fstype": "vfat", "maj:min": "8:1",
                "ro": False, "mountpoints": ["/media/test/AM_HATSU"]}
        with patch.object(volumes, "run", return_value=json.dumps({"blockdevices": [disk]})), \
                patch.object(volumes, "validated") as validate:
            volumes.linux(self.root)
            validate.assert_called_once_with(disk["mountpoints"][0], self.serial.lower(), os.makedev(8, 1))
            link.unlink()
            link.symlink_to(self.root)
            with self.assertRaises(ValueError):
                volumes.linux(self.root)
