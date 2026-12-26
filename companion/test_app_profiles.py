"""Mock receiver and foreground process only. Use disposable local rules."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import struct
import tempfile
from threading import get_ident
import unittest
from unittest.mock import patch

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QWidget

import app_profiles as profiles
import device


def rules():
    result = [dict(apps=[], pairs=[]) for _ in range(4)]
    result[3] = dict(apps=["Code.exe", "App Two.EXE"], pairs=[[4, 82], [82, 4]])
    return result


class Rules(unittest.TestCase):
    def test_foreground_returns_only_basename_or_default(self):
        with patch.object(profiles.ctypes, "windll", create=True) as dll, \
                patch.object(profiles.sys, "platform", "win32"):
            def image(handle, flags, output, size):
                output.value = r"C:\Apps\CODE.EXE"
                return True

            dll.kernel32.QueryFullProcessImageNameW.side_effect = image
            dll.user32.GetForegroundWindow.side_effect = [1, 1, 2, 3, 0]
            self.assertEqual(profiles.foreground(), "code.exe")
            self.assertEqual(profiles.foreground(), "")
            self.assertEqual(profiles.foreground(), "")
            self.assertEqual(dll.kernel32.CloseHandle.call_count, 2)

    def test_compile(self):
        apps, slots = profiles.compile_rules(rules())
        self.assertEqual(apps, {"code.exe": 4, "app two.exe": 4})
        self.assertEqual(slots, {4: bytes([4, 82, 82, 4]) + bytes(6)})
        data = rules()
        data[0]["apps"] = ["code.exe"]
        data[0]["pairs"] = [[k, k + 1] for k in range(4, 9)]
        with self.assertRaisesRegex(ValueError, "repeats"):
            profiles.compile_rules(data)
        data[0]["apps"] = ["Other.exe"]
        self.assertEqual(len(profiles.compile_rules(data)[1][1]), 10)

    def test_invalid(self):
        for name in ("", "C:\\App.exe", "*/App.exe", "*.exe", "app", "app.exe;app.exe"):
            data = rules()
            data[3]["apps"] = [name]
            with self.assertRaises(ValueError):
                profiles.compile_rules(data)
        for pairs in ([], [[4, 0]], [[3, 4]], [[4, 83]], [[4, 4]], [[4, 5], [4, 6]],
                      [[4, 224]], [[4.0, 6]], [[k, k + 1] for k in range(4, 10)]):
            data = rules()
            data[3]["pairs"] = pairs
            with self.assertRaises(ValueError):
                profiles.compile_rules(data)


class Transport(unittest.TestCase):
    endpoint = device.RECEIVER, b"rx"

    def setUp(self):
        self.controller = self.enterContext(patch.object(device, "controller",
            return_value=(device.RECEIVER, None, b"rx")))
        self.feature = self.enterContext(patch.object(device, "feature_device"))
        self.foreground = self.enterContext(patch.object(profiles, "foreground", return_value="code.exe"))
        self.dev = self.feature.return_value
        self.dev.get_feature_report.side_effect = self.report
        self.dev.send_feature_report.side_effect = self.receive
        self.flags = 35
        self.slot = self.mask = 0
        self.packets = []
        self.apps, self.slots = profiles.compile_rules(rules())

    def report(self, number, size):
        self.assertEqual(size, 16)
        if number == 1:
            return device.MAGIC + struct.pack("<IB7B", *device.DEFAULT, 75, 84, self.flags, 0, 0, 1, 1)
        self.assertEqual(number, 5)
        return b"\x05HX\x01" + bytes([0, self.slot, self.mask]) + bytes(9)

    def receive(self, packet):
        self.worker = get_ident()
        self.packets.append(packet)
        op, slot = packet[4:6]
        if op == 2:
            self.mask |= 1 << (slot - 1)
        elif op == 3:
            self.slot = slot
        elif op == 4:
            self.mask = self.slot = 0
        return len(packet)

    def test_must_be_same_unlocked_capable_receiver_with_both_links(self):
        for flags in (3, 33, 34):
            self.flags = flags
            with self.assertRaises(ValueError):
                profiles.exchange(self.endpoint, profiles.UPLOAD, self.slots)
        self.feature.reset_mock()
        for name, path in ((device.DIRECT, b"rx"), (device.RECEIVER, b"changed")):
            self.controller.return_value = name, None, path
            with self.assertRaises(ValueError):
                profiles.exchange(self.endpoint, profiles.UPLOAD, self.slots)
            self.controller.assert_called_with(usb_only=True)
        self.feature.assert_not_called()
        self.assertFalse(self.packets)

    def test_upload_refresh_default_and_stop(self):
        profiles.exchange(self.endpoint, profiles.UPLOAD, self.slots)
        self.flags = 34
        args = self.endpoint, self.apps, self.slots
        last = profiles.refresh(*args, None)
        self.assertEqual(last[0], 4)
        self.assertEqual(profiles.refresh(*args, last), last)
        profiles.refresh(*args, (4, last[1] - 1))
        self.foreground.return_value = ""
        self.assertEqual(profiles.refresh(*args, last)[0], 0)
        profiles.exchange(self.endpoint, profiles.CLEAR)
        clear = b"\x05HX\x01\x04" + bytes(11)
        select = b"\x05HX\x01\x03"
        self.assertEqual(self.packets, [clear, b"\x05HX\x01\x02\x04" + self.slots[4],
                                        select + b"\x04" + bytes(10), select + b"\x04" + bytes(10),
                                        select + bytes(11), clear])
        self.assertEqual(self.dev.open_path.call_count, self.dev.close.call_count)

    def test_missing_slots_short_writes_and_failed_confirmation(self):
        with self.assertRaises(ValueError):
            profiles.refresh(self.endpoint, self.apps, self.slots, None)
        self.assertFalse(self.packets)
        for result in (15, 16):
            self.dev.send_feature_report.side_effect = None
            self.dev.send_feature_report.return_value = result
            with self.assertRaises(OSError):
                profiles.exchange(self.endpoint, profiles.UPLOAD, self.slots)
        self.dev.get_feature_report.side_effect = [self.report(1, 16), bytes(16)]
        with self.assertRaises(ValueError):
            profiles.exchange(self.endpoint, profiles.CLEAR)

    def test_one_retry_rechecks_focus_and_never_retries_changed_receiver(self):
        args = self.endpoint, self.apps, self.slots, None
        with patch.object(profiles.time, "sleep"), patch.object(profiles, "exchange") as send:
            self.foreground.side_effect = ["code.exe", "", "code.exe", "code.exe", "code.exe"]
            send.side_effect = [OSError(), None]
            self.assertEqual(profiles.refresh(*args)[0], 0)
            self.assertEqual([c.args[-1] for c in send.call_args_list], [4, 0])
            send.reset_mock()
            send.side_effect = OSError("persistent USB error")
            with self.assertRaises(OSError):
                profiles.refresh(*args)
            self.assertEqual(send.call_count, 2)
            send.reset_mock()
            send.side_effect = ValueError("receiver changed")
            with self.assertRaises(ValueError):
                profiles.refresh(*args)
            send.assert_called_once()

    def start_dialog(self):
        self.app = QApplication.instance() or QApplication([])
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "app-profiles.json"
        self.enterContext(patch.object(profiles, "rules_path", return_value=path))
        parent = QWidget()
        self.addCleanup(parent.close)
        parent.controller = self.endpoint
        parent.pool = self.enterContext(ThreadPoolExecutor(max_workers=1))
        profiles.save_rules(rules())
        dialog = profiles.ProfilesDialog(parent)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        dialog.show()
        self.app.processEvents()
        self.assertFalse(dialog.timer.isActive())
        self.foreground.assert_not_called()
        self.controller.assert_not_called()
        with patch.object(profiles.sys, "platform", "win32"):
            dialog.enable()
        dialog.reject()
        self.assertTrue(dialog.timer.isActive())
        for _ in range(2):
            dialog.job.result(timeout=2)
            dialog.tick()
        self.assertEqual(self.slot, 4)
        self.assertNotEqual(self.worker, get_ident())
        self.assertIn("PROFILE 4", dialog.badge.text())
        self.assertEqual(json.loads(path.read_text("utf-8")), rules())
        return dialog

    def test_dialog_starts_off_and_continues_hidden_until_stop(self):
        dialog = self.start_dialog()
        dialog.disable()
        dialog.job.result(timeout=2)
        dialog.tick()
        self.assertEqual((self.slot, self.mask), (0, 0))
        self.assertFalse(dialog.timer.isActive())
        dialog.shutdown()
        self.foreground.assert_called_once()

    def test_shutdown_during_active_profile(self):
        dialog = self.start_dialog()
        dialog.shutdown()
        dialog.pool.shutdown()
        dialog.shutdown()
        self.assertEqual((self.slot, self.mask), (0, 0))
        self.assertFalse(dialog.timer.isActive())
        self.foreground.assert_called_once()
