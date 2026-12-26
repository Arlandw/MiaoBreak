"""Windows foreground-app overlays for the USB receiver. Only rules are persisted."""
import ctypes
from ctypes import wintypes
import json
import ntpath
from pathlib import Path
import re
import sys
import time

from PySide6.QtCore import QIODevice, QSaveFile, QStandardPaths, QTimer
from PySide6.QtWidgets import (QComboBox, QDialog, QFileDialog, QFrame, QGridLayout,
                               QHBoxLayout, QLineEdit, QStackedWidget, QVBoxLayout)

import device
import unlock
from firmware_dialog import button, label
from layout import USAGE
from motion import SegmentedBar

UPLOAD, SELECT, CLEAR = 2, 3, 4


def compile_rules(rules):
    """Return executable -> slot and slot -> ten-byte payload. Empty slots keep their numbers."""
    if not isinstance(rules, list) or len(rules) != 4:
        raise ValueError("Expected four profile slots.")
    apps, slots = {}, {}
    for slot, rule in enumerate(rules, 1):
        if (not isinstance(rule, dict) or rule.keys() != {"apps", "pairs"}
                or not isinstance(rule["apps"], list) or not isinstance(rule["pairs"], list)):
            raise ValueError(f"Invalid profile {slot}.")
        names, pairs = rule["apps"], rule["pairs"]
        if not names and not pairs:
            continue
        if not names or not 1 <= len(pairs) <= 5:
            raise ValueError(f"Profile {slot} needs an app and one to five key changes.")
        for name in names:
            if (not isinstance(name, str) or name != name.strip() or len(name) > 255
                    or not re.fullmatch(r'[^<>:"/\\|?*;\x00-\x1f]+\.exe', name, re.I)):
                raise ValueError(f"Profile {slot} needs a filename like Code.exe without a path.")
            if name.casefold() in apps:
                raise ValueError(f"Profile {slot} repeats an app. Enter each app only once.")
            apps[name.casefold()] = slot
        data = bytearray()
        for pair in pairs:
            if (not isinstance(pair, list) or len(pair) != 2
                    or any(type(key) is not int or not 4 <= key <= 82 for key in pair)):
                raise ValueError(f"Profile {slot} needs both keys on each used row.")
            if pair[0] == pair[1] or pair[0] in data[::2]:
                raise ValueError(f"Profile {slot} needs unique inputs. Each key must change.")
            data.extend(pair)
        slots[slot] = bytes(data).ljust(10, b"\0")
    return apps, slots


def rules_path():
    root = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)
    return Path(root) / "app-profiles.json"


def save_rules(rules):
    apps, slots = compile_rules(rules)
    path = rules_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    file = QSaveFile(str(path))
    data = json.dumps(rules, indent=2).encode("utf-8")
    if (not file.open(QIODevice.OpenModeFlag.WriteOnly) or file.write(data) != len(data)
            or not file.commit()):
        raise OSError("Could not save app profiles on this PC.")
    return apps, slots


def foreground():
    """Request limited process information. Unavailable or changing windows use the default."""
    if sys.platform != "win32":
        return ""
    user, kernel = ctypes.windll.user32, ctypes.windll.kernel32
    user.GetForegroundWindow.restype = wintypes.HWND
    user.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                  ctypes.POINTER(wintypes.DWORD))
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    hwnd = user.GetForegroundWindow()
    pid = wintypes.DWORD()
    if not hwnd or not user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid)):
        return ""
    handle = kernel.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return ""
    try:
        size = wintypes.DWORD(32768)
        path = ctypes.create_unicode_buffer(size.value)
        if (kernel.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(size))
                and hwnd == user.GetForegroundWindow()):
            return ntpath.basename(path.value).casefold()
        return ""
    finally:
        kernel.CloseHandle(handle)


def exchange(expected, op, slots=None, selected=0):
    name, _, path = device.controller(usb_only=True)
    if name != device.RECEIVER or not path or (name, path) != expected:
        raise ValueError("Connect the same Hatsu receiver by USB and refresh Companion.")
    dev = device.feature_device(path)

    def send(command, slot=0, payload=bytes(10)):
        packet = device.RX_MAGIC + bytes((command, slot)) + payload
        if len(packet) != 16 or dev.send_feature_report(packet) != 16:
            raise OSError("Incomplete receiver transfer.")

    def read():
        status = device.radio_status(bytes(dev.get_feature_report(5, 16)))
        return status["active"], status["approved"]

    try:
        dev.open_path(path)
        raw = bytes(dev.get_feature_report(1, 16))
        state = device.decode(raw)
        if not raw[11] & 32:
            raise ValueError("This receiver firmware lacks app profiles.")
        _, current_mask = read()
        mask = sum(1 << (slot - 1) for slot in slots or {})
        if op == UPLOAD:
            if not state["split"]:
                raise ValueError("Wake both halves and press Dot + U before starting.")
            if not state["unlocked"]:
                raise device.UnlockRequired(name, path=path)
            send(CLEAR)
            if read() != (0, 0):
                raise OSError("Could not clear the previous profiles.")
            for slot, payload in slots.items():
                send(UPLOAD, slot, payload)
        elif op == SELECT:
            if current_mask != mask or (selected and selected not in slots):
                raise ValueError("Receiver profiles changed. Unlock and start again.")
            send(SELECT, selected)
        elif op == CLEAR:
            send(CLEAR)
        else:
            raise ValueError("Invalid profile command.")
        if read() != (selected, mask):
            raise OSError("Receiver did not confirm the profile change.")
    finally:
        dev.close()


def refresh(expected, apps, slots, previous):
    slot = apps.get(foreground(), 0)
    if previous and previous[0] == slot and time.monotonic() - previous[1] < 0.9:
        return previous
    try:
        exchange(expected, SELECT, slots, slot)
    except OSError:
        # Only selection is idempotent. Recheck focus, device and approval on retry.
        time.sleep(0.15)
        slot = apps.get(foreground(), 0)
        exchange(expected, SELECT, slots, slot)
    return slot, time.monotonic()


class ProfilesDialog(QDialog):
    """Retain one dialog for the lifetime of the main window, even when hidden."""

    def __init__(self, parent, combo_type=QComboBox):
        super().__init__(parent)
        self.pool = parent.pool
        self.job = self.endpoint = self.previous = self.operation = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.setObjectName("window")
        self.setWindowTitle("Hatsu  /  App profiles")
        self.resize(700, 620)
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(12)
        head = QHBoxLayout()
        head.addWidget(label("App profiles", "title"), 1)
        self.badge = label("OFF", "accent")
        head.addWidget(self.badge)
        root.addLayout(head)
        root.addWidget(label("Switch plain base-layer keys on USB by foreground app. Home row mods "
                             "and other hold-tap keys keep their bindings. Other apps use your usual layout."))
        self.stack = QStackedWidget()
        self.tabs = SegmentedBar([f"Profile {n}" for n in range(1, 5)], self.stack.setCurrentIndex)
        root.addWidget(self.tabs)
        root.addWidget(self.stack, 1)
        self.fields = [self.page(n, combo_type) for n in range(1, 5)]
        root.addWidget(label("While switching is on, Companion checks the foreground executable name "
                             "even with this dialog closed. No window titles, keystrokes or activity "
                             "history are collected. Quit Companion to end switching."))
        self.status = label("Wake both halves and press Dot + U to start. Profiles load into receiver RAM.")
        self.status.setMinimumHeight(38)
        root.addWidget(self.status)
        foot = QHBoxLayout()
        root.addLayout(foot)
        foot.addWidget(button("Close", self.reject))
        foot.addStretch()
        self.save = button("Save locally", self.persist)
        self.start = button("Save and start", self.enable)
        self.stop = button("Stop switching", self.disable)
        for item in (self.save, self.start, self.stop):
            foot.addWidget(item)
        self.controls()
        self.load()

    def page(self, slot, combo_type):
        panel = QFrame()
        panel.setObjectName("surface")
        grid = QGridLayout(panel)
        grid.setContentsMargins(18, 14, 18, 14)
        grid.setSpacing(9)
        self.stack.addWidget(panel)
        grid.addWidget(label("EXECUTABLE NAMES   /   SEPARATE WITH SEMICOLONS", "tag"), 0, 0, 1, 4)
        names = QLineEdit()
        names.setAccessibleName(f"Profile {slot} executable names")
        names.setPlaceholderText("Code.exe; notepad.exe")
        grid.addWidget(names, 1, 0, 1, 3)
        grid.addWidget(button("Browse…", lambda: self.browse(names)), 1, 3)
        rows = []
        for col, title in ((0, "PRESS"), (2, "SEND")):
            grid.addWidget(label(title, "tag"), 2, col)
            grid.setColumnStretch(col, 1)
        for row in range(5):
            pair = (combo_type(), combo_type())
            rows.append(pair)
            for col, field, title in ((0, pair[0], "input"), (2, pair[1], "output")):
                field.setAccessibleName(f"Profile {slot} row {row + 1} {title}")
                field.addItem("Unused", 0)
                for key in range(4, 83):
                    field.addItem(USAGE[key], key)
                grid.addWidget(field, row + 3, col)
            grid.addWidget(label("→", "online"), row + 3, 1)
            reset = button("Clear", lambda checked=False, p=pair: self.clear_pair(p))
            reset.setAccessibleName(f"Clear profile {slot} row {row + 1}")
            grid.addWidget(reset, row + 3, 3)
        return names, rows

    @staticmethod
    def clear_pair(pair):
        for field in pair:
            field.setCurrentIndex(0)

    def browse(self, names):
        path, _ = QFileDialog.getOpenFileName(self, "Choose an app", "", "Applications (*.exe)")
        if path:
            names.setText("; ".join(filter(None, (names.text().strip(), ntpath.basename(path)))))

    def load(self):
        try:
            path = rules_path()
            if path.stat().st_size > 2 * 1024 * 1024:
                raise ValueError("Oversized profile file.")
            rules = json.loads(path.read_text("utf-8"))
            compile_rules(rules)
            for (names, rows), rule in zip(self.fields, rules):
                names.setText("; ".join(rule["apps"]))
                for row, pair in zip(rows, rule["pairs"]):
                    for field, key in zip(row, pair):
                        field.setCurrentIndex(field.findData(key))
        except FileNotFoundError:
            pass
        except (OSError, ValueError, RecursionError):
            self.status.setText("Could not load app-profiles.json. Saving will replace that file.")

    def persist(self):
        rules = []
        for names, rows in self.fields:
            apps = [name.strip() for name in names.text().split(";") if name.strip()]
            pairs = [[a.currentData(), b.currentData()] for a, b in rows
                     if a.currentData() or b.currentData()]
            rules.append(dict(apps=apps, pairs=pairs))
        try:
            self.apps, self.slots = save_rules(rules)
        except (OSError, ValueError) as exc:
            self.status.setText(str(exc))
            return False
        self.status.setText("Saved on this PC. Press Dot + U before starting.")
        return True

    def controls(self):
        idle = self.endpoint is None
        self.stack.setEnabled(idle)
        self.save.setEnabled(idle)
        self.start.setVisible(idle)
        self.start.setEnabled(sys.platform == "win32")
        self.stop.setVisible(not idle)
        self.stop.setEnabled(not idle and self.operation != CLEAR)
        if sys.platform != "win32":
            self.status.setText("Automatic switching requires Windows.")

    def enable(self):
        if sys.platform != "win32" or not self.persist():
            return
        if not self.slots:
            self.status.setText("Add an app and at least one key change to start switching.")
            return
        controller = self.parent().controller
        if controller[0] != device.RECEIVER or not controller[1]:
            self.status.setText("Saved locally. Connect a Hatsu receiver by USB and refresh Companion.")
            return
        self.endpoint = controller
        self.operation = UPLOAD
        self.controls()
        self.status.setText("Loading profiles into receiver RAM…")
        self.job = self.pool.submit(exchange, self.endpoint, UPLOAD, self.slots)
        self.timer.start(100)

    def disable(self):
        if self.job:
            self.job.cancel()
        self.operation = CLEAR
        self.controls()
        self.badge.setText("OFF")
        self.status.setText("Switching stopped. Clearing receiver profiles…")
        self.job = self.pool.submit(exchange, self.endpoint, CLEAR)

    def tick(self):
        if self.job and not self.job.done():
            return
        try:
            if self.job:
                self.previous = self.job.result()
                self.job = None
                if self.operation == CLEAR:
                    self.finish("Switching stopped. Receiver profiles cleared. Local rules kept.")
                    return
                if self.previous:
                    slot = self.previous[0]
                    self.badge.setText(f"ON   /   PROFILE {slot}" if slot else "ON   /   DEFAULT")
                    return
                self.status.setText("Switching stays on while Companion runs. Stop switching to edit.")
            self.operation = SELECT
            self.job = self.pool.submit(refresh, self.endpoint, self.apps, self.slots, self.previous)
        except device.UnlockRequired as exc:
            self.finish("Saved locally. Switching is off.")
            if self.isVisible() and unlock.guide(self, exc.endpoint):
                self.status.setText("Unlocked. Click Save and start to enable switching.")
        except Exception as exc:
            self.finish(f"Switching stopped. {exc} Active remaps expire within 3 seconds.")

    def finish(self, message):
        self.timer.stop()
        self.job = self.endpoint = self.previous = None
        self.badge.setText("OFF")
        self.status.setText(message)
        self.controls()

    def shutdown(self):
        self.timer.stop()
        if self.job:
            self.job.cancel()
        # Best effort only. The receiver expires its lease even if the worker is busy at exit.
        if self.endpoint:
            self.pool.submit(exchange, self.endpoint, CLEAR)
        self.job = self.endpoint = self.previous = None
