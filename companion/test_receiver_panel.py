"""Offscreen receiver diagnostics with synthetic telemetry and isolated storage."""
from concurrent.futures import ThreadPoolExecutor
import json
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import get_ident
from unittest import TestCase
from unittest.mock import patch

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QWidget

import device
from receiver_panel import ReceiverPanel, comparison
from receiver_history import (DAY, WEEK, LIMIT, ReceiverHistory, confirmed_modes,
                              percent, summarize)


class BatteryHistory(TestCase):
    def test_discharge_only_with_continuous_readings(self):
        def discharge(rows, slot):
            return summarize([(*r, 1, 1, 0, 0) for r in rows], rows[-1][0]).rates[slot-1]
        rows = [(t, 80 - t // 900, 0) for t in range(0, 1801, 30)]
        self.assertIn("4.0 pts/h", discharge(rows, 1))
        self.assertIn("Steady", discharge(rows, 2))
        self.assertNotIn("pts/h", discharge(rows[:-1], 1))
        self.assertNotIn("pts/h", discharge(rows[:12] + rows[14:], 1))
        for value in (None, 79, 85):
            self.assertNotIn("pts/h", discharge(rows + [(1830, value, 0)], 1))
        for bad in (True, False, 101, -1, 255, 23.5, "99", None):
            self.assertIsNone(percent(bad))

    def test_bounded_and_reload(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "battery.json"
            now = DAY * 2
            path.write_text(json.dumps([[now - i, 20, 90] for i in range(LIMIT + 100, 0, -1)]))
            original = path.read_bytes()
            log = ReceiverHistory(path.with_suffix(".sqlite3"))
            rows = log.record(now, (0, None)).rows
            self.assertEqual(len(rows), LIMIT)
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(ReceiverHistory(log.path).record(now, (0, None)).rows, rows)
            self.assertEqual(log.record(now + DAY + 1, (50, 80)).rows, [(now + DAY + 1, 50, 80)])
            log.record(now + WEEK + 1, (49, 79))
            db = sqlite3.connect(log.path)
            try:
                self.assertEqual(db.execute("SELECT count(*) FROM samples").fetchone()[0], 2)
            finally:
                db.close()

    def test_discard_bad_rows(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "battery.json"
            path.write_text('[{}, 0, [5, false, 0], [4, 2, 1], [6, 255, 101], [120, 1, 2]]')
            self.assertEqual(ReceiverHistory(path.with_suffix(".sqlite3")).record(10, (12, 44)).rows,
                             [(5, None, 0), (6, None, None), (10, 12, 44)])
            path = path.with_name("bad.json")
            path.write_text("[")
            self.assertEqual(ReceiverHistory(path.with_suffix(".sqlite3")).record(15, (0, 14)).rows, [(15, 0, 14)])

    def test_mode_switch_and_partial_negotiation(self):
        radio = dict(mode=2, links=(True, True), intervals=(30, 7.5), latencies=(9, 0))
        self.assertEqual(confirmed_modes(radio), (2, None))
        self.assertEqual(confirmed_modes(dict(radio, links=(False, True))), (None, None))
        self.assertEqual(confirmed_modes({}), (None, None))
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.sqlite3"
            history = ReceiverHistory(path)
            for t in range(0, 1801, 60):
                history.record(t, (90-t//450, 88), (1, 1))
            history = ReceiverHistory(path)
            result = history.record(1810, (86, 88), confirmed_modes(radio))
            self.assertEqual(result.rates, ("Collecting readings", "Mode unconfirmed"))
            self.assertEqual(result.totals[1], [[1800, 4], [1800, 0]])
            self.assertEqual(result.totals[2], [[0, 0], [0, 0]])
            for t in range(0, 1801, 60):
                result = history.record(1810+t, (86-t//900, 88), (2, None))
            self.assertIn("4.0 pts/h", result.rates[0])
            self.assertEqual(result.totals[2], [[1800, 2], [0, 0]])
            self.assertIn("8.0 pts/h", comparison(*result.totals[1][0]))

    def test_pool_short_sessions_without_counting_offline_or_unconfirmed_drops(self):
        rows = [(t, 99-t//900, 95, 0, 0, 5, 5) for t in range(0, 901, 30)]
        rows += [(930, None, 95, None, 0, 6, 5), (960, 79, 96, None, 0, 6, 5)]
        rows += [(1000+t, 75-t//900, 96, 0, 0, 6, 5) for t in range(0, 901, 30)]
        result = summarize(rows, 1900)
        self.assertEqual(result.totals[0], [[1800, 2], [1870, 0]])
        self.assertIn("Collecting", result.rates[0])
        self.assertIn("4.0 pts/h", comparison(*result.totals[0][0]))
        self.assertEqual(summarize(rows + [(1920, 20, 93, 0, 0, 7, 5)], 1920).totals[0],
                         [[1800, 2], [1890, 3]])
        self.assertEqual(summarize(rows + [(1965, 20, 93, 0, 0, 6, 5)], 1965).totals, result.totals)


def state(**changes):
    radio = dict(mode=0, links=(True, True), intervals=(7.5, 30.0),
                 latencies=(0, 9), disconnects=(2, 255), retries=12)
    return {**dict(left=0, right=91, split=True, unlocked=True, radio=radio), **changes}


class PanelTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        location = patch("receiver_panel.QStandardPaths.writableLocation", return_value=tmp.name)
        location.start()
        self.addCleanup(location.stop)
        self.window = QWidget()
        self.addCleanup(self.window.close)
        self.window.pool = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(self.window.pool.shutdown)
        self.panel = ReceiverPanel(self.window)
        self.addCleanup(self.panel.shutdown)
        self.panel.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)

    def drain(self):
        for _ in range(2):
            self.window.pool.submit(lambda: None).result(timeout=3)
            self.panel.finish()

    def test_availability_and_isolated_hidden_recording(self):
        panel = self.panel
        fake = state()
        fake["radio"]["links"] = (True, False)
        panel.observe(fake, b"receiver-one")
        self.drain()
        self.assertFalse(panel.isVisible())
        self.assertEqual(panel.trend.rows[-1][1:], ((0,), (None,)))
        self.assertEqual(panel.cells[0][3].text(), "7.5 ms")
        self.assertEqual(panel.cells[0][4].text(), "0 events")
        self.assertEqual(panel.cells[1][0].text(), "Offline")
        self.assertEqual(panel.cells[1][3].text(), "—")
        self.assertEqual(panel.cells[1][5].text(), "255")
        self.assertFalse(panel.mode.isEnabled())
        first = panel.history.path
        self.assertNotIn("receiver-one", first.name)
        panel.observe(state(radio=None, left=255), b"receiver-two")
        self.drain()
        self.assertNotEqual(panel.history.path, first)
        self.assertEqual([r[1:] for r in panel.trend.rows], [((None,), (91,))])
        self.assertFalse(panel.mode.isEnabled())
        panel.show()
        self.assertFalse(panel.grab().isNull())
        panel.observe(None, None)
        self.assertEqual(panel.trend.rows, [])
        self.assertEqual(panel.cells[1][1].text(), "—")

    def test_background_totals_survive_sleep_restart_and_day_boundary(self):
        panel = self.panel
        fake = state(left=90, right=88)
        fake["radio"].update(intervals=(7.5, 7.5), latencies=(30, 30))
        with patch("receiver_panel.time.time") as clock:
            for t in range(0, 1801, 60):
                clock.return_value = 2 * DAY + t
                fake["left"] = 90 - t//900
                panel.observe(fake, b"sleep")
                self.drain()
            self.assertFalse(panel.isVisible())
            self.assertIn("4.0 pts/h", panel.averages[0][0].text())
            self.assertIn("Collecting", panel.averages[0][1].text())
            panel.observe(None, None)
            self.assertEqual(panel.averages[0][0].text(), "—")
            clock.return_value = 4 * DAY
            fake["radio"].update(mode=2, intervals=(30, 30), latencies=(9, 9))
            fake["left"] = 55
            panel.observe(fake, b"sleep")
            self.drain()
            self.assertEqual(len(panel.trend.rows), 1)
            self.assertIn("4.0 pts/h", panel.averages[0][0].text())
            self.assertIn("Collecting", panel.cells[0][2].text())
            self.assertEqual(panel.averages[2][0].text(), "—")
            clock.return_value = 10 * DAY
            panel.observe(fake, b"sleep")
            self.drain()
            self.assertEqual(panel.averages[0][0].text(), "—")
            panel.tabs.group.button(1).click()
            self.assertIs(panel.pages.currentWidget(), panel.trend)

    def test_mode_gate_worker_and_failed_readback(self):
        panel = self.panel
        ui = get_ident()

        def change(vendor, index):
            self.assertNotEqual(get_ident(), ui)
            result = state()
            result["radio"]["mode"] = index
            return result

        with patch.object(device, "set_performance", side_effect=change) as send:
            for fake in (state(unlocked=False), state(split=False), state(radio=None)):
                panel.observe(fake, b"usb")
                self.assertFalse(panel.mode.isEnabled())
                panel.change_mode(1)
            send.assert_not_called()
            panel.observe(state(), b"usb")
            panel.mode.activated.emit(2)
            self.assertFalse(panel.mode.isEnabled())
            panel.change_mode(1)
            self.drain()
            send.assert_called_once_with(b"usb", 2)
            self.assertEqual(panel.mode.currentIndex(), 2)
            send.side_effect = IOError("Unconfirmed")
            panel.mode.setCurrentIndex(1)
            panel.mode.activated.emit(1)
            self.drain()
            self.assertEqual(panel.mode.currentIndex(), 2)
            self.assertIn("Unconfirmed", panel.status.text())
            self.assertTrue(panel.mode.isEnabled())

    def test_replacing_receiver_discards_previous_mode_result(self):
        panel = self.panel
        panel.observe(state(), b"old")
        self.drain()
        with patch.object(device, "set_performance", return_value=state(left=76)):
            panel.change_mode(2)
            panel.write.result(timeout=3)
            panel.observe(state(left=94, unlocked=False), b"new")
            self.drain()
        self.assertEqual(panel.cells[0][1].text(), "94%")
        self.assertFalse(panel.mode.isEnabled())
        self.assertIn("unlock", panel.status.text())

    def test_history_error_does_not_hide_live_data(self):
        with patch.object(ReceiverHistory, "record", side_effect=OSError("Read only")):
            self.panel.observe(state(), b"usb")
            self.drain()
        self.assertIn("Could not save", self.panel.count.text())
        self.assertEqual(self.panel.cells[1][1].text(), "91%")
        self.assertTrue(self.panel.mode.isEnabled())
