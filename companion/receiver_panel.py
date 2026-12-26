"""Local battery trends and temporary radio settings for a USB receiver."""
from datetime import datetime
from hashlib import sha256
from pathlib import Path
import time

from PySide6.QtCore import QStandardPaths, Qt, QTimer
from PySide6.QtWidgets import (QComboBox, QDialog, QFrame, QGridLayout,
                               QHBoxLayout, QPushButton, QStackedWidget, QVBoxLayout)

from battery import COLORS, Trend, label
from motion import SegmentedBar
from receiver_history import MODES, TARGETS, ReceiverHistory, confirmed_modes, percent
import device
import unlock


def comparison(seconds, drop):
    if not seconds:
        return "—"
    minutes = seconds // 60
    elapsed = f"{minutes // 60} h {minutes % 60:02} min" if minutes >= 60 else (
        f"{minutes} min" if minutes else "<1 min")
    value = f"{drop * 3600 / seconds:.1f} pts/h" if seconds >= 1800 and drop >= 2 else "Collecting"
    return f"{value}   ·   {elapsed}"


def line(layout):
    row = QHBoxLayout()
    layout.addLayout(row)
    return row


class ReceiverPanel(QDialog):
    def __init__(self, parent, combo_type=QComboBox):
        super().__init__(parent)
        self.pool = parent.pool
        self.vendor = self.history = self.sample = self.write = None
        self.displayed = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.finish)
        self.setObjectName("window")
        self.setWindowTitle("Hatsu  /  Receiver")
        self.resize(840, 672)
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 22)
        root.setSpacing(12)
        head = line(root)
        head.addWidget(label("Receiver", "title"), 1)
        self.updated = label("", "small")
        head.addWidget(self.updated)
        cards = line(root)
        self.cells = []
        for index, color in enumerate(COLORS, 1):
            frame = QFrame()
            frame.setObjectName("panel")
            cards.addWidget(frame, 1)
            grid = QGridLayout(frame)
            grid.setContentsMargins(16, 12, 16, 12)
            title = label(f"●   SLOT {index}", "tag")
            title.setStyleSheet("color:" + color)
            grid.addWidget(title, 0, 0)
            grid.setColumnStretch(0, 1)
            cells = []
            for i, field in enumerate(("", "Last reported", "Current drain", "BLE interval",
                                       "Peripheral latency", "Disconnects")):
                if field:
                    grid.addWidget(label(field, "small"), i, 0)
                value = label("—", "metric" if i == 1 else "")
                grid.addWidget(value, i, 1, Qt.AlignmentFlag.AlignRight)
                cells.append(value)
            self.cells.append(cells)
        bar = line(root)
        self.pages = QStackedWidget()
        self.tabs = SegmentedBar(["By mode  /  7 days", "Graph  /  24 h"], self.pages.setCurrentIndex)
        self.tabs.setFixedSize(356, 34)
        bar.addWidget(self.tabs)
        bar.addStretch(1)
        self.count = label("", "small")
        bar.addWidget(self.count)
        table = QFrame()
        table.setObjectName("surface")
        grid = QGridLayout(table)
        grid.setContentsMargins(18, 12, 18, 12)
        grid.addWidget(label("RADIO MODE", "tag"), 0, 0)
        for i, color in enumerate(COLORS, 1):
            heading = label(f"SLOT {i}   /   DRAIN & TIME", "tag")
            heading.setStyleSheet(f"color:{color}")
            grid.addWidget(heading, 0, i)
            grid.setColumnStretch(i, 2)
        grid.setColumnStretch(0, 1)
        self.averages = []
        for index, mode in enumerate(MODES, 1):
            grid.addWidget(label(mode), index, 0)
            values = (label("—"), label("—"))
            for i, value in enumerate(values, 1):
                grid.addWidget(value, index, i)
            self.averages.append(values)
        self.pages.addWidget(table)
        self.trend = Trend()
        self.pages.addWidget(self.trend)
        root.addWidget(self.pages, 1)
        root.addWidget(label("Rates need 30 minutes and a 2-point drop. Keep Companion open or minimized to log locally.", "small"))
        radio = line(root)
        radio.addWidget(label("RADIO MODE", "accent"))
        self.mode = combo_type()
        self.mode.setAccessibleName("Receiver radio mode")
        self.mode.setPlaceholderText("Unavailable")
        self.mode.addItems(MODES)
        self.mode.activated.connect(self.change_mode)
        radio.addWidget(self.mode)
        self.target = label("", "small")
        radio.addWidget(self.target, 1)
        self.failures = label("", "small")
        radio.addWidget(self.failures)
        root.addWidget(label("Mode resets on receiver restart. Disconnect and scan failure counts restart at boot and wrap after 255.", "small"))
        footer = line(root)
        self.status = label("", "small")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        footer.addWidget(self.status, 1)
        self.unlock = QPushButton("Unlock Hatsu")
        self.unlock.setAutoDefault(False)
        self.unlock.clicked.connect(self.request_unlock)
        footer.addWidget(self.unlock)
        done = QPushButton("Close")
        done.clicked.connect(self.close)
        footer.addWidget(done)
        self.observe(None, None)

    def show_totals(self, totals=None):
        for index, cells in enumerate(self.averages):
            for slot, cell in enumerate(cells):
                cell.setText(comparison(*totals[index][slot]) if totals else "—")

    def request_unlock(self):
        if self.vendor and unlock.guide(self, (device.RECEIVER, None, self.vendor)):
            self.parent().refresh()

    def observe(self, state, vendor):
        if vendor != self.vendor:
            if self.write:
                self.write.cancel()
                self.write = None
            if self.history:
                self.pool.submit(self.history.record, int(time.time()), (None, None))
            self.history = self.sample = None
            self.displayed = None
            self.trend.rows = []
            self.trend.update()
            self.count.clear()
            self.show_totals()
            self.vendor = vendor
            if vendor:
                base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)
                name = sha256(vendor).hexdigest()[:16] + ".sqlite3"
                self.history = ReceiverHistory(Path(base) / "receiver" / name)
        state = state or {}
        self.updated.setText("Last check   " + datetime.now().strftime("%H:%M:%S")
                             if state else "Receiver unavailable")
        radio = state.get("radio") or {}
        links = radio.get("links", (True, True) if state.get("split") else (None, None))
        levels = tuple(percent(state.get(key)) if linked is not False else None
                       for key, linked in zip(("left", "right"), links))
        for i, (cells, linked, level) in enumerate(zip(self.cells, links, levels)):
            link, charge, rate, interval, latency, drops = cells
            link.setText("Linked" if linked else "Offline" if linked is False else "Link unknown")
            charge.setText("—" if level is None else f"{level}%")
            if level is None or not self.trend.rows:
                rate.setText("No reading" if level is None else "Collecting readings")
            actual = radio.get("intervals", (None, None))[i]
            events = radio.get("latencies", (None, None))[i]
            interval.setText(f"{actual:g} ms" if linked and actual is not None else "—")
            latency.setText(f"{events} events" if linked and events is not None else "—")
            drops.setText(str(radio.get("disconnects", ("—", "—"))[i]))
        if self.history:
            self.sample = self.pool.submit(self.history.record, int(time.time()), levels,
                                           confirmed_modes(radio), radio.get("disconnects", (None, None)))
            self.timer.start(75)
        self.failures.setText(f"Scan failures   {radio.get('retries', '—')}")
        self.current = radio.get("mode", -1)
        self.unlock.setVisible(bool(vendor and radio and state.get("split") and all(links)
                                    and not state.get("unlocked") and not self.write))
        self.ready = bool(vendor and self.current in range(len(MODES))
                          and state.get("unlocked") and state.get("split") and all(links))
        if not self.write:
            self.mode.setEnabled(self.ready)
            self.mode.setCurrentIndex(self.current)
            if self.current in range(len(MODES)):
                ms, events = TARGETS[self.current]
                self.target.setText(f"Target   {ms:g} ms   /   {events} events")
            else:
                self.target.clear()
            self.status.setText("Radio details unavailable." if not radio else
                                "Wake both halves to change mode." if not all(links) or not state.get("split") else
                                "Press Dot + U to unlock changes." if not state.get("unlocked") else
                                "Select a mode to request new link parameters. Actual values appear above.")

    def change_mode(self, index):
        if not self.ready or self.write or index == self.current or index not in range(len(MODES)):
            return
        self.mode.setEnabled(False)
        self.status.setText("Requesting radio mode…")
        self.write = self.pool.submit(device.set_performance, self.vendor, index)
        self.timer.start(75)

    def finish(self):
        if self.sample and self.sample.done():
            job, self.sample = self.sample, None
            try:
                snapshot = job.result()
                if snapshot is not self.displayed:
                    self.displayed = snapshot
                    self.trend.rows = [(t, (a,), (b,)) for t, a, b in snapshot.rows]
                    self.trend.update()
                    for cells, rate in zip(self.cells, snapshot.rates):
                        cells[2].setText(rate)
                    self.show_totals(snapshot.totals)
                    self.count.setText(f"Local time   /   Samples in 24 h   {len(snapshot.rows):,}")
            except OSError:
                self.displayed = None
                self.count.setText("Could not save local history.")
                self.show_totals()
                for cells in self.cells:
                    cells[2].setText("—")
        if self.write and self.write.done():
            job, self.write = self.write, None
            self.mode.setEnabled(self.ready)
            self.mode.setCurrentIndex(self.current)
            try:
                self.observe(job.result(), self.vendor)
                self.status.setText(f"{MODES[self.current]} requested. Check the negotiated values above.")
            except device.UnlockRequired:
                self.ready = False
                self.mode.setEnabled(False)
                self.unlock.show()
                self.status.setText("Unlock to change the radio mode.")
                if self.isVisible():
                    self.request_unlock()
            except Exception as error:
                self.status.setText(str(error))
        if not self.sample and not self.write:
            self.timer.stop()

    def shutdown(self):
        self.timer.stop()
        if self.write:
            self.write.cancel()
