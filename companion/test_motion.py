"""Exercise live Qt controls without displaying windows or touching USB."""
from unittest import TestCase
from unittest.mock import patch

from PySide6.QtCore import QAbstractAnimation, Qt
from PySide6.QtWidgets import QApplication

import hatsu
import motion


class MotionTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = hatsu.Window(False)
        self.addCleanup(self.window.close)
        self.window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        self.window.show()
        self.app.processEvents()

    def test_reverse_mid_slide(self):
        w = self.window
        bar = w.nav.parent()
        with patch.object(motion, "reduced", return_value=False):
            w.nav.button(2).click()
            bar._anim.setCurrentTime(46)
            position = bar._pos
            self.assertTrue(0 < position < 2)
            w.nav.button(0).click()
            self.assertAlmostEqual(bar._pos, position)
            self.assertEqual(w.pages.currentIndex(), 0)
            bar._anim.setCurrentTime(bar._anim.duration())
            w.pages._anim.setCurrentTime(w.pages._anim.duration())
            self.assertFalse(w.pages._fade.isEnabled())
            self.assertEqual(bar._pos, 0)

    def test_no_flash_for_quick_operations(self):
        rail = self.window.activity
        rail.set_active(True)
        self.assertTrue(rail._delay.isActive())
        rail.set_active(False)
        self.assertFalse(rail._delay.isActive())
        self.assertEqual(rail._alpha, 0)
        self.assertEqual(rail._sweep.state(), QAbstractAnimation.State.Stopped)
        with patch.object(self.window.pool, "submit"):
            self.window.refresh(background=True)
            self.assertFalse(rail._delay.isActive())
            self.window.pending = None

    def test_activity_finishes_and_stops(self):
        rail = self.window.activity
        with patch.object(motion, "reduced", return_value=False):
            rail.set_active(True)
            rail._delay.stop()
            rail._begin()
            rail._fade.setCurrentTime(55)
            self.assertGreater(rail._alpha, 0)
            rail.set_active(False)
            rail._fade.setCurrentTime(rail._fade.duration())
            self.assertEqual(rail._alpha, 0)
            self.assertEqual(rail._sweep.state(), QAbstractAnimation.State.Stopped)

    def test_reduced_motion_and_idle(self):
        w = self.window
        with patch.object(motion, "reduced", return_value=True), patch("board.reduced", return_value=True):
            w.nav.button(2).click()
            w.layers.button(1).click()
            self.assertEqual(w.nav.parent()._pos, 2)
            self.assertEqual(w.board.layer, 1)
            self.assertFalse(w.pages._fade.isEnabled())
            for mode in hatsu.device.MODES:
                w.show_profile((mode << 16, 0))
                self.assertFalse(w.board.grab().isNull())
                self.assertFalse(w.board.timer.isActive())
            w.beacon.set_state("connected")
            self.assertEqual(w.beacon._pulse.state(), QAbstractAnimation.State.Stopped)

    def test_speed_change_preserves_phase(self):
        board = self.window.board
        board._phase = 23.5
        board._last_paint = 100
        with patch("board.time.monotonic", return_value=100.02):
            board.profile = (4 << 16 | 1 << 22, 0)
            board.grab()
        self.assertAlmostEqual(board._phase, 24.5)

    def test_chart_changes_opacity_without_moving_sample(self):
        chart = self.window.battery.trend
        chart.resize(500, 180)
        chart.rows = [(980, (75, 4.1), (25, 3.6))]
        with patch("battery.time.time", return_value=1000):
            for opacity in (.60, 1.0):
                chart._on_reveal(opacity)
                image = chart.grab().toImage()
                scale = image.devicePixelRatio()
                x = round((68 + (chart.width() - 92) * 280 / 300) * scale)
                y = round((12 + (chart.height() - 46) * .25) * scale)
                self.assertGreater(image.pixelColor(x, y).lightness(), 65)

    def test_hidden_step_rail_keeps_latest_position(self):
        rail = motion.ActivityRail(steps=4)
        rail.set_step(3)
        self.assertEqual(rail._step_pos, 3)
        rail.set_step(0)
        self.assertEqual(rail._step_pos, 0)
