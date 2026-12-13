from concurrent.futures import Future
from unittest import TestCase
from unittest.mock import Mock, patch

import hatsu
import device


class Settings(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = hatsu.QApplication.instance() or hatsu.QApplication([])

    def setUp(self):
        w = self.window = hatsu.Window(False)
        self.addCleanup(w.close)
        w.timer.stop()
        w.error = Mock()
        self.endpoint = (device.DIRECT, b"test")
        self.state = dict(profile=device.DEFAULT, host=0, left=99, right=98,
                          unlocked=True, split=True)
        self.result = (device.DIRECT, "COM4", b"test", self.state)
        job = Future()
        job.set_result(self.result)
        w.pending = "scan", job
        w.tick()

    def run_save(self, result, edit=False):
        w = self.window
        with patch.object(hatsu, "scan", side_effect=[self.result, result]) as scan, \
                patch.object(hatsu.time, "monotonic", return_value=100) as clock:
            w.write_settings()
            w.pending[1].result(timeout=2)
            for i in range(3):
                clock.return_value = 100+i
                w.tick()
                self.assertIn(f"{3-i} s", w.apply.text())
                self.assertFalse(w.apply.isEnabled())
                w.refresh()
                self.assertEqual(scan.call_count, 1)
            if edit:
                w.sleep.setCurrentIndex(1)
            clock.return_value = 103
            w.tick()
            self.assertIn("Verifying", w.apply.text())
            w.pending[1].exception(timeout=2)
            w.tick()
            scan.assert_called_with(None, False, self.endpoint)
            self.assertEqual(scan.call_count, 2)

    def test_countdown_and_fresh_read(self):
        self.run_save(self.result)
        self.assertIn("Verified on keyboard", self.window.guidance.text())
        self.assertTrue(self.window.apply.isEnabled())

    def test_new_edits_preserved(self):
        self.run_save(self.result, edit=True)
        self.assertTrue(self.window.dirty)
        self.assertEqual(self.window.board.profile[1], 1)
        self.assertNotIn("Verified", self.window.guidance.text())

    def test_mismatch(self):
        self.run_save((*self.result[:3], dict(self.state, profile=(3 << 16, 1))))
        self.assertIn("unconfirmed", self.window.guidance.text())
        self.assertTrue(self.window.dirty)

    def test_disconnect(self):
        self.run_save(OSError("Disconnected"))
        self.assertIn("unconfirmed", self.window.guidance.text())
        self.assertFalse(self.window.apply.isEnabled())

    def test_readback_refuses_other_device(self):
        with patch.object(device, "controller", return_value=(device.DIRECT, "COM4", b"other")), \
             patch.object(device, "exchange") as exchange:
            with self.assertRaises(ValueError):
                hatsu.scan(None, False, self.endpoint)
            exchange.assert_not_called()
