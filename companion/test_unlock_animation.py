"""Unlock guide timing, confirmation and lifecycle without showing a window."""
from unittest import TestCase
from unittest.mock import patch

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

import motion
import unlock_animation as guide


class Timeline(TestCase):
    def test_teaches_the_chord_in_order(self):
        frames = [(i / 200, guide.guide_pose(i / 200)) for i in range(int(guide.PERIOD * 200))]
        tapped = [t for t, pose in frames if pose.u > 0]
        held = [t for t, pose in frames if pose.dot == 1]
        self.assertLess(held[0], tapped[0])
        self.assertGreater(held[-1], tapped[-1])
        self.assertTrue(all(pose.dot == 1 for _, pose in frames if pose.u > 0))
        self.assertTrue(all(pose.success == pose.lock == 0 for _, pose in frames))
        for step in range(3):
            self.assertEqual(max(pose.steps[step] for _, pose in frames), 1)

    def test_loop_has_no_seam(self):
        first, last = guide.guide_pose(0), guide.guide_pose(guide.PERIOD - 1e-6)
        self.assertEqual((first.dot, first.u, first.steps), (last.dot, last.u, last.steps))
        self.assertAlmostEqual(first.dot_focus, last.dot_focus)
        self.assertEqual(last.trace, 0)

    def test_success_continues_from_the_current_pose(self):
        start = guide.guide_pose(1.6)
        first = guide.success_pose(0, start)
        self.assertEqual((first.dot, first.u, first.sweep), (start.dot, start.u, start.sweep))
        last = guide.success_pose(guide.SUCCESS, start)
        self.assertEqual((last.dot, last.u, last.sweep), (0, 0, 3))
        self.assertEqual((last.success, last.lock, last.wave), (1, 1, 1))


class Widget(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def make(self, reduced=False):
        for target in (patch.object(motion, "reduced", return_value=reduced),
                       patch.object(guide.time, "monotonic", side_effect=lambda: self.now)):
            target.start()
            self.addCleanup(target.stop)
        self.now = 100.0
        widget = guide.UnlockAnimation()
        widget.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        widget.resize(590, 320)
        self.addCleanup(widget.close)
        return widget

    def test_timer_follows_visibility(self):
        widget = self.make()
        self.assertFalse(widget._timer.isActive())
        widget.show()
        self.assertTrue(widget._timer.isActive())
        widget.hide()
        self.assertFalse(widget._timer.isActive())
        self.now += 60
        widget.show()
        self.assertEqual(widget._pose(), guide.guide_pose(0))

    def test_success_plays_once_and_stops(self):
        widget = self.make()
        widget.show()
        self.now += 1.6
        held = widget._pose()
        widget.set_unlocked(True)
        self.assertEqual(widget._pose().dot, held.dot)
        self.assertIn("unlocked", widget.accessibleDescription())
        self.now += .3
        widget.set_unlocked(True)
        self.assertEqual(widget._start, 101.6)
        self.now += guide.SUCCESS
        widget._tick()
        self.assertFalse(widget._timer.isActive())
        self.assertEqual(widget._pose(), guide.UNLOCKED)
        widget.hide()
        widget.show()
        self.assertFalse(widget._timer.isActive())
        widget.set_unlocked(False)
        self.assertTrue(widget._timer.isActive())
        self.assertEqual(widget._pose().success, 0)

    def test_reduced_motion_is_still(self):
        widget = self.make(reduced=True)
        widget.show()
        self.assertFalse(widget._timer.isActive())
        self.assertEqual(widget._pose(), guide.STILL)
        widget.set_unlocked(True)
        self.assertFalse(widget._timer.isActive())
        self.assertEqual(widget._pose(), guide.UNLOCKED)

    def test_renders_every_state_and_size(self):
        widget = self.make()
        for size in ((420, 240), (590, 300), (590, 340), (1100, 420)):
            widget.resize(*size)
            images = []
            for pose in (guide.guide_pose(0), guide.guide_pose(1.6), guide.STILL, guide.UNLOCKED):
                with patch.object(widget, "_pose", return_value=pose):
                    images.append(widget.grab().toImage())
            self.assertFalse(any(a == b for i, a in enumerate(images) for b in images[i + 1:]))
