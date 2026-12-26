"""Replay synthetic battery reports through Companion without a connected Hatsu.

Run with the Companion Python environment. The discharge rates are test inputs,
identical across modes. This checks reporting, not the electrical cost of BLE.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
import struct
from tempfile import TemporaryDirectory
import time
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QWidget

import device
import receiver_panel as panel
from receiver_history import DAY


def report(mode, levels, links):
    interval, latency = panel.TARGETS[mode]
    flags = 32 | (2 if links == 3 else 0)
    packet = device.MAGIC + struct.pack("<IB7B", *device.DEFAULT, *levels, flags, 0, 0, 1, 1)
    state = device.decode(packet)
    interval = int(interval / 1.25)
    radio = bytes([mode, 0, 0, links, interval, interval, latency, latency, 0, 0, 0, 0])
    state["radio"] = device.radio_status(device.RX_MAGIC + radio)
    return state


def day(minute):
    # Stale values during sleep deliberately test whether offline slots are masked.
    if minute <= 240:
        return (83 - minute // 30, 83 - minute // 20), 3
    if minute < 300:
        return (75, 71), 0
    if minute <= 540:
        t = minute - 300
        return (75 - t // 30, 71 - t // 20), 1 if 60 < t < 75 else 3
    if minute <= 600:
        t = minute - 540
        return (67 + 33 * t // 60, 59 + 41 * t // 60), 3
    if minute < 1380:
        return (100, 100), 0
    if minute == 1380:
        return (255, 255), 3  # Linked, waiting for the first battery notification.
    t = minute - 1381
    return (99 - t // 30, 98 - t // 20), 3


def replay(parent, mode, start, clock):
    view = panel.ReceiverPanel(parent)
    endpoint = f"simulation-{mode}".encode()
    waiting, missing = "Collecting readings", "No reading"
    checkpoints = {
        29: (waiting, waiting), 60: ("2.0 pts/h", "3.0 pts/h"),
        240: ("2.0 pts/h", "3.0 pts/h"), 241: (missing, missing),
        300: (waiting, waiting), 361: ("2.0 pts/h", missing),
        375: ("1.6 pts/h", waiting), 540: ("2.0 pts/h", "3.3 pts/h"),
        600: (waiting, waiting), 601: (missing, missing),
        1380: (missing, missing), 1381: (waiting, waiting),
        1440: ("Down 1 pt", "2.0 pts/h"),
    }
    print(f"\n{panel.MODES[mode]} / synthetic readings")
    try:
        for minute in range(1441):
            levels, links = day(minute)
            clock.return_value = start + minute * 60
            view.observe(report(mode, levels, links), endpoint)
            view.sample.result(timeout=5)
            view.finish()
            if minute == 120:
                # Force a fresh load from the temporary on-disk history.
                view.history = panel.ReceiverHistory(view.history.path)
            if minute not in checkpoints:
                continue
            rates = [cells[2].text() for cells in view.cells]
            labels = [cells[1].text() for cells in view.cells]
            print(f"  {minute//60:02}:{minute%60:02}   " +
                  "  |  ".join(f"{level} {rate}" for level, rate in zip(labels, rates)))
            for i, expected in enumerate(checkpoints[minute]):
                valid = links & (1 << i) and levels[i] <= 100
                if expected not in rates[i] or labels[i] != (f"{levels[i]}%" if valid else "—"):
                    raise AssertionError((mode, minute, i, expected, labels[i], rates[i]))
        if len(view.trend.rows) != 1441 or view.mode.currentIndex() != mode:
            raise AssertionError("History or mode did not survive replay")
        if view.trend.grab().isNull():
            raise AssertionError("History chart failed to render")
    finally:
        view.shutdown()
        view.close()


def switch_modes(parent, start, clock):
    """Compare the panel with a mode-specific calculation on the same trace."""
    view = panel.ReceiverPanel(parent)
    try:
        print("\nSynthetic mode switch / assumed 4 pts/h for one hour, then 2 pts/h")
        for mode, offset, initial, step in ((1, 0, 83, 15), (2, 3604, 79, 30)):
            for minute in range(61):
                clock.return_value = start + offset + minute * 60
                level = initial - minute // step
                view.observe(report(mode, (level, level), 3), b"simulation-switch")
                view.sample.result(timeout=5)
                view.finish()
        totals = view.history.snapshot.totals
        print("  Panel after switch:", view.cells[0][2].text())
        for mode, values in zip(panel.MODES, view.averages):
            print(" ", mode, values[0].text())
        if "2.0 pts/h" not in view.cells[0][2].text() or totals[2] != [[3600, 2]] * 2:
            raise AssertionError("Endurance includes pre-switch drain")
        # The four seconds between modes belong to neither mode.
        if totals[0] != [[0, 0]] * 2 or totals[1] != [[3600, 4]] * 2:
            raise AssertionError("Mode boundary incorrectly attributed")
    finally:
        view.shutdown()
        view.close()


def main():
    app = QApplication.instance() or QApplication([])
    parent = QWidget()
    start = int(time.time()) - DAY
    print("Synthetic day starting at 83% per slot. Assumed active drain: 2 and 3 points/hour.")
    with TemporaryDirectory() as folder, ThreadPoolExecutor(1) as pool, \
            patch.object(panel.QStandardPaths, "writableLocation", return_value=folder), \
            patch.object(panel.time, "time") as clock, \
            patch.object(device, "feature_device", side_effect=AssertionError("Unexpected HID access")):
        parent.pool = pool
        for mode in range(len(panel.MODES)):
            replay(parent, mode, start, clock)
        if len(list((Path(folder) / "receiver").glob("*.sqlite3"))) != len(panel.MODES):
            raise AssertionError("Expected one isolated history per run")
        switch_modes(parent, start, clock)
    parent.close()
    app.processEvents()
    print("Daily checkpoints passed. Temporary histories removed.")


if __name__ == "__main__":
    main()
