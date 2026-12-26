"""Unlock prompts must preserve edits and never replay a write."""
from concurrent.futures import Future
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

import actions
import device
import hatsu
import keymap
import unlock
from action_editor import ActionsDialog
from editor import Editor, save


RX = device.RECEIVER, "COM9", b"receiver"


def completed(value):
    job = Future()
    if isinstance(value, Exception):
        job.set_exception(value)
    else:
        job.set_result(value)
    return job


class ProbeTests(TestCase):
    def test_disconnect_and_controller_swap(self):
        for endpoint in ((None, None, None), (*RX[:2], b"other"), (device.DIRECT, *RX[1:])):
            with patch.object(device, "controller", return_value=endpoint), patch.object(device, "exchange") as read:
                with self.assertRaises(ValueError):
                    unlock.probe(RX)
                read.assert_not_called()

    def test_controller_confirms_unlock_with_read_only_report(self):
        for path in (RX, (device.DIRECT, device.wireless.PREFIX + "test", b"ble")):
            with patch.object(device, "controller", return_value=path), patch.object(device, "exchange") as read:
                read.return_value = dict(unlocked=True, split=True)
                self.assertEqual(unlock.probe(path), (True, True))
                read.assert_called_once_with(path[2])

    def test_studio_only(self):
        endpoint = device.DIRECT, "COM1", None
        with patch.object(device, "controller", return_value=endpoint), patch.object(device, "studio_port"), \
                patch.object(device, "Session") as session, patch.object(device.time, "sleep"):
            session.return_value.query.side_effect = [device.field(1, device.DIRECT.encode()), 0]
            self.assertEqual(unlock.probe(endpoint), (False, None))
            session.return_value.change.assert_not_called()


class UnlockTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.enterContext(patch("receiver_panel.QStandardPaths.writableLocation", return_value=folder))
        w = self.window = hatsu.Window(False)
        w.timer.stop()
        self.addCleanup(w.pool.shutdown)
        self.addCleanup(w.close)
        self.locked = dict(profile=device.DEFAULT, host=0, left=80, right=81, unlocked=False, split=True,
                           radio=dict(mode=2, links=(True, True)))
        self.live = keymap.reference()
        self.live.update(controller=device.RECEIVER, identity="test")

    def test_no_success_on_failed_poll_and_timer_stops_on_cancel(self):
        d = unlock.UnlockDialog(self.window, RX)
        d.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        d.show()
        for result in (OSError("Disconnected"), (False, False), (False, True)):
            d.job = completed(result)
            d.check()
            self.assertFalse(d.dismiss.isActive())
            self.assertTrue(d.poll.isActive())
        d.job = Future()
        d.reject()
        self.assertTrue(d.job.cancelled())
        self.assertFalse(d.poll.isActive())

    def test_success_only_after_confirmation(self):
        d = unlock.UnlockDialog(self.window, RX)
        d.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        d.show()
        d.poll.stop()
        d.job = completed((True, True))
        d.check()
        self.assertTrue(d.dismiss.isActive())
        self.assertFalse(d.poll.isActive())
        self.assertEqual(d.heading.text(), "Hatsu unlocked")
        d.reject()

    def test_settings_guide_does_not_save(self):
        w = self.window
        w.pending = "scan", completed((*RX, self.locked))
        w.tick()
        self.assertEqual(w.apply.text(), "Unlock Hatsu")
        self.assertFalse(w.receiver_panel.unlock.isHidden())
        w.sleep.setCurrentIndex(1)
        with patch.object(unlock, "guide", side_effect=[False, True]) as prompt, \
                patch.object(hatsu, "scan", return_value=(*RX, dict(self.locked, unlocked=True))) as scan:
            w.apply.click()
            self.assertIsNone(w.pending)
            scan.assert_not_called()
            w.apply.click()
            prompt.assert_called_with(w, RX)
            w.pending[1].result(timeout=2)
            w.tick()
            scan.assert_called_once_with(None, False)
            self.assertTrue(w.dirty)
            self.assertEqual(w.board.profile[1], 1)
            self.assertEqual(w.apply.text(), "Apply to Hatsu")

    def test_retry_read_once_even_if_still_locked(self):
        w = self.window
        w.controller, w.port = (RX[0], RX[2]), RX[1]
        with patch.object(unlock, "guide", return_value=True) as prompt, \
                patch.object(device, "read_layout", side_effect=device.UnlockRequired(*RX)) as read:
            w.read_layout()
            for _ in range(2):
                w.pending[1].exception(timeout=2)
                w.tick()
            self.assertIsNone(w.pending)
            prompt.assert_called_once_with(w, RX)
            self.assertEqual(read.call_count, 2)

    def test_keymap_save_relock_keeps_draft(self):
        editor = Editor(self.window)
        editor.reset(self.live)
        editor.swap(13, 19)
        draft = editor.draft
        with patch.object(unlock, "guide", return_value=True), \
                patch.object(device, "controller", return_value=RX), \
                patch.object(device, "apply_layout", side_effect=device.UnlockRequired(*RX)) as write:
            editor.run(save, self.live, draft)
            editor.job.exception(timeout=2)
            editor.finish()
            self.assertIsNone(editor.job)
            self.assertIs(editor.draft, draft)
            self.assertTrue(editor.apply.isEnabled())
            write.assert_called_once()

    def test_actions_retry_read_then_preserve_unsaved_changes(self):
        dialog = ActionsDialog(self.window)
        with patch.object(unlock, "guide", return_value=True), patch.object(actions, "exchange", side_effect=[
                device.UnlockRequired(*RX), (actions.blank(), False, RX[2]), device.UnlockRequired(*RX)]) as run:
            dialog.run()
            for _ in range(2):
                dialog.job.exception(timeout=2)
                dialog.finish()
            run.assert_called_with(expected=RX[2], with_path=True)
            previous = dialog.previous
            dialog.mt.setValue(225)
            dialog.run(previous, actions.encode(dialog.values()))
            dialog.job.exception(timeout=2)
            dialog.finish()
            self.assertEqual(run.call_count, 3)
            self.assertIsNone(dialog.job)
            self.assertEqual(dialog.mt.value(), 225)
            self.assertEqual(dialog.previous, previous)
            self.assertTrue(dialog.apply.isEnabled())
