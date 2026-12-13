"""All devices are temporary directories. These tests never enumerate USB."""
from pathlib import Path
import json
import shutil
import struct
import tempfile
import unittest
from unittest.mock import patch

from PySide6.QtWidgets import QApplication
import updater as u
import firmware_dialog as ui


def exported(app):
    # Nonempty settings contain a sentinel that must never get into either application.
    data = app.ljust(0xe9000, b"\xff")
    data[0xdb000:0xdb007] = b"PRIVATE"
    blocks = bytearray()
    for i in range(3728):
        blocks.extend(struct.pack("<8I", 0x0a324655, 0x9e5d5157, 0x2000, 0x1000 + i*256,
                                  256, i, 3728, 0x23a400b7))
        blocks.extend(data[i*256:i*256+256] + bytes(220) + bytes.fromhex("306fb10a"))
    return bytes(blocks)


class Updates(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.release = u.bundled(u.ACTIONS_LABEL)
        cls.rc = u.bundled("Recovery  /  v1.1 candidate")
        cls.base = u.bundled("Baseline  /  v1.0 Enhanced")

    def test_actions_keeps_verified_right(self):
        pair = u.bundled(u.ACTIONS_LABEL)
        self.assertEqual(pair["right"],self.rc["right"])
        self.assertEqual(u.local_pair(u.ACTIONS),pair)
        self.assertEqual(next(iter(u.BUILDS)),u.ACTIONS_LABEL)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "backups"
        self.drive = u.Drive(Path(tmp.name) / "disk", "0102030405060708")
        self.drive.path.mkdir()
        self.info = self.drive.path / "INFO_UF2.TXT"
        self.info.write_bytes(b"UF2 Bootloader 0.8.0 lib/nrfx\r\nBoard-ID: nRF52840-AM-Hatsu\r\n")
        self.current = self.drive.path / "CURRENT.UF2"
        self.output = self.drive.path / "HATSU.UF2"
        self.current.write_bytes(exported(u.application(self.base["right"], "right")))
        self.snap = u.inspect(self.drive)

    def test_usb_mapping(self):
        row = dict(usb=[self.drive.serial], count=1, letter="D",
                   disk=r"USBSTOR\DISK&VEN_ADAFRUIT&PROD_NRF_UF2&REV_1.0\C&1A&0&0102030405060708&0")
        self.assertEqual(u.match_drive(row).serial, self.drive.serial)
        for change in [dict(count=2), dict(usb=[]), dict(usb=row["usb"]*2), dict(letter=""),
                       dict(disk="other"), dict(usb=["1111111111111111"]), dict(usb=[""])]:
            with self.assertRaises(ValueError):
                u.match_drive({**row, **change})

    def test_roundtrip_both_halves(self):
        for side in ("right", "left"):
            self.current.write_bytes(exported(u.application(self.base[side], side)))
            self.assertEqual(u.inspect(self.drive).rollback, self.base[side])
            with patch.object(u, "detect", return_value=self.drive):
                snap, target, _, _ = ui.review(next(iter(u.BUILDS)), side, self.root, None)
                self.assertFalse(self.output.exists())
                with self.assertRaises(ValueError):
                    ui.review(next(iter(u.BUILDS)), "right" if side == "left" else "left", self.root, None)
            # The mock drive disappears after the transfer and mounts with new code.
            with patch.object(u.time, "sleep", side_effect=lambda _: self.current.unlink()):
                folder, detached = u.install(snap, target, self.root, lambda: self.drive, lambda _: None)
            self.assertTrue(detached)
            self.assertEqual((folder / "CURRENT.UF2").read_bytes(), snap.raw)
            self.assertEqual((folder / "rollback.uf2").read_bytes(), self.base[side])
            self.assertIn(b"PRIVATE", snap.raw)
            self.assertNotIn(b"PRIVATE", self.output.read_bytes())
            self.assertEqual(self.output.read_bytes(), self.release[side])
            self.current.write_bytes(exported(u.application(self.output.read_bytes(), side)))
            self.output.unlink()
            updated = u.inspect(self.drive)
            self.assertEqual(u.verify_last(self.root, updated), folder.name[:15])
            with self.assertRaises(ValueError):
                u.verify_last(self.root, snap)
            with patch.object(u, "detect", return_value=self.drive):
                self.assertEqual(ui.review(ui.VERIFY, side, self.root, None)[1], target)
            rollback, _ = u.previous(self.root, updated)
            self.assertEqual(rollback, self.base[side])
            with patch.object(u.time, "sleep"):
                _, detached = u.install(updated, rollback, self.root, lambda: self.drive, lambda _: None)
            self.assertFalse(detached)
            self.assertEqual(self.output.read_bytes(), self.base[side])
            self.output.unlink()

    def test_backup_binding(self):
        folder = u.backup(self.root, self.snap, self.release["right"])
        with self.assertRaises(ValueError):
            u.previous(self.root, self.snap)
        self.current.write_bytes(exported(u.application(self.release["right"], "right")))
        now = u.inspect(self.drive)
        meta = folder / "record.json"
        record = json.loads(meta.read_text())
        meta.write_text(json.dumps({**record, "serial": "another"}))
        with self.assertRaises(ValueError):
            u.previous(self.root, now)
        meta.write_text(json.dumps(record))
        (folder / "rollback.uf2").write_bytes(self.release["left"])
        with self.assertRaises(ValueError):
            u.previous(self.root, now)

    def test_reject_changes_and_backup_failures(self):
        def run(probe=lambda: self.drive, root=None):
            u.install(self.snap, self.release["right"], root or self.root, probe, lambda _: None)
        with self.assertRaises(ValueError):
            run(lambda: u.Drive(self.drive.path, "1111111111111111"))
        with self.assertRaises(ValueError):
            run(root=self.drive.path / "nested")
        with patch.object(u, "save_file", side_effect=OSError("disk full")), self.assertRaises(OSError):
            run()
        self.current.write_bytes(exported(u.application(self.release["right"], "right")))
        with self.assertRaises(ValueError):
            run()
        self.assertFalse(self.output.exists())

    def test_reject_unsafe_input(self):
        for raw in [self.snap.raw, self.release["left"], self.release["right"][:-1]]:
            with self.assertRaises(ValueError):
                u.install(self.snap, raw, self.root, lambda: self.drive, lambda _: None)
        altered = bytearray(self.snap.raw)
        altered[1024+32] ^= 1
        self.current.write_bytes(altered)
        with self.assertRaises(ValueError):
            u.inspect(self.drive)
        self.current.write_bytes(self.snap.raw)
        self.info.write_bytes(b"UF2 Bootloader 0.8.0 lib\nBoard-ID: OTHER\n")
        with self.assertRaises(ValueError):
            u.inspect(self.drive)
        self.assertFalse(self.output.exists())

    def test_no_overwrite(self):
        self.output.write_bytes(b"previous transfer")
        with self.assertRaises(OSError):
            u.install(self.snap, self.release["right"], self.root, lambda: self.drive, lambda _: None)
        self.assertEqual(self.output.read_bytes(), b"previous transfer")
        with self.assertRaisesRegex(ValueError, "no complete transfer"):
            u.verify_last(self.root, self.snap)

    def test_local_pair(self):
        self.assertEqual(u.local_pair(u.RECOVERY), self.rc)
        copy = self.root / "pair"
        shutil.copytree(u.RECOVERY, copy)
        (copy / "radio-left.uf2").write_bytes(self.base["left"])
        with self.assertRaises(ValueError):
            u.local_pair(copy)
        (copy / "SHA256SUMS").write_text("".join(
            f"{u.digest(p.read_bytes())}  {p.name}\n" for p in copy.glob("*.uf2")))
        with self.assertRaises(ValueError):
            u.local_pair(copy)

    def test_ui_change_invalidates_review(self):
        dialog = ui.FirmwareDialog(None, self.root)
        with patch.object(u, "detect", return_value=self.drive):
            dialog.scan_drive()
            dialog.reject()
            self.assertIsNotNone(dialog.future)
            dialog.future.result(timeout=4)
            dialog.finish()
            self.assertIsNotNone(dialog.ready)
            dialog.source.setCurrentIndex(1)
            self.assertIsNone(dialog.ready)
            dialog.write()
            self.assertFalse(self.output.exists())
        dialog.reject()

    def test_automatic_review_and_manual_install(self):
        dialog = ui.FirmwareDialog(None, self.root)
        dialog.setAttribute(ui.Qt.WidgetAttribute.WA_DontShowOnScreen)
        dialog.show()
        with patch.object(u, "detect", return_value=self.drive), patch.object(u, "reconnect", return_value=True):
            dialog.scan_arrival()
            dialog.future.result(timeout=4)
            dialog.finish()
            self.assertFalse(self.output.exists())
            self.assertEqual(dialog.commit.text(), "Install on right")
            with patch.object(u.time, "sleep", side_effect=lambda _: self.current.unlink()):
                dialog.commit.click()
                self.assertFalse(dialog.commit.isEnabled())
                self.assertFalse(dialog.close_button.isEnabled())
                dialog.future.result(timeout=4)
                dialog.finish()
                self.assertEqual(self.output.read_bytes(), self.release["right"])
                self.assertEqual(dialog.head.text(), "Keyboard reconnected")
                # Windows announces the HID keyboard after the UF2 volume disappears.
                dialog.scan_arrival()
                self.assertIsNone(dialog.future)
                self.assertEqual(dialog.head.text(), "Keyboard reconnected")
                self.current.write_bytes(exported(u.application(self.output.read_bytes(), "right")))
                dialog.source.setCurrentText(ui.VERIFY)
                dialog.scan_arrival()
                dialog.future.result(timeout=4)
                dialog.finish()
                self.assertEqual(dialog.head.text(), "Last transfer verified")
        dialog.reject()

    @unittest.skipUnless(u.os.name == "nt", "Windows drive letters")
    def test_removing_volume_never_queries_current_uf2(self):
        path = u.match_drive(dict(usb=[self.drive.serial], count=1, letter="E",
            disk=r"USBSTOR\DISK&VEN_ADAFRUIT&PROD_NRF_UF2&REV_1.0\C&1A&0&0102030405060708&0")).path
        with patch("ctypes.windll.kernel32.GetLogicalDrives", side_effect=[0, 20, 4]) as mask, \
                patch.object(Path, "stat", side_effect=AssertionError("volume accessed")), \
                patch.object(u.time, "sleep"):
            self.assertTrue(u.wait_for_detach(path))
            self.assertEqual(mask.call_count, 3)

    def test_transient_detach_error_after_left_restart(self):
        image = self.release["left"]
        self.current.write_bytes(exported(u.application(image, "left")))
        snap = u.inspect(self.drive)
        error = OSError("The parameter is incorrect")
        error.winerror = 87
        with patch.object(u, "detect", return_value=self.drive), patch.object(u.time, "sleep"), \
                patch.object(u, "drive_present", side_effect=[error, True, False]) as poll, \
                patch.object(u, "reconnect", return_value=True) as live:
            folder, status, _ = ui.transfer(snap, image, self.root, lambda _: None)
            self.assertEqual(status, "Keyboard reconnected")
            self.assertEqual(poll.call_count, 3)
            live.assert_called_once_with(snap)
            self.assertEqual((folder / "sent.sha256").read_text(), u.digest(image))
            self.assertEqual(self.output.read_bytes(), image)
        with patch.object(u, "drive_present", side_effect=error), patch.object(u.time, "sleep"):
            self.assertFalse(u.wait_for_detach(self.drive.path))

    def test_reconnect_is_not_assumed(self):
        with patch.object(u, "install", return_value=(self.root, False)), patch.object(u, "reconnect") as live:
            _, status, _ = ui.transfer(self.snap, self.base["right"], self.root, lambda _: None)
            self.assertEqual(status, "Drive still mounted")
            live.assert_not_called()
        with patch.object(u, "install", return_value=(self.root, True)), patch.object(u, "reconnect", return_value=False):
            _, status, _ = ui.transfer(self.snap, self.base["right"], self.root, lambda _: None)
            self.assertEqual(status, "Reconnect unconfirmed")
