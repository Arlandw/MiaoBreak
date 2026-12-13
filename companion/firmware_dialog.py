"""One half per explicit transaction. All drive I/O runs off the UI thread."""
from concurrent.futures import ThreadPoolExecutor
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QStandardPaths, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QDialog, QLabel, QVBoxLayout, QHBoxLayout, QFrame,
                               QPushButton, QComboBox, QFileDialog)
import updater
from motion import ActivityRail

LOCAL = "Local Direct pair…"
UNDO = "Previous backup  /  same device"
VERIFY = "Verify last transfer"
STEPS = ("01   CONNECT", "02   REVIEW", "03   TRANSFER", "04   CHECK")


def label(caption, style="small"):
    item = QLabel(caption)
    item.setTextFormat(Qt.TextFormat.PlainText)
    item.setWordWrap(True)
    item.setObjectName(style)
    return item


def button(caption, slot, style="", cls=QPushButton):
    b = cls(caption)
    b.setAutoDefault(False)
    b.setDefault(False)
    b.setObjectName(style)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.clicked.connect(slot)
    return b


def review(source, side, root, local):
    if source == updater.WIRELESS_LABEL and side != "left":
        raise ValueError("Wireless v1.2 updates only the left. Keep the v1.1 right.")
    pair = None
    if source == LOCAL:
        pair = updater.local_pair(local)
    elif source not in (UNDO, VERIFY):
        pair = updater.bundled(source)
    snap = updater.inspect(updater.detect())
    if snap.side != side:
        raise ValueError(f"Detected the {snap.side} half. Select {snap.side.title()} to review it.")
    if source == VERIFY:
        source = "Transfer  /  " + updater.verify_last(root, snap)
        payload = snap.rollback
    elif source == UNDO:
        payload, stamp = updater.previous(root, snap)
        source = "Backup  /  " + stamp
    else:
        payload = pair[side]
    release = updater.exact(payload, side)
    return snap, payload, release, source


def transfer(snap, payload, root, progress):
    folder, detached = updater.install(snap, payload, root, updater.detect, progress)
    if not detached:
        return folder, "Drive still mounted", "Keep USB connected. Check the drive before retrying."
    progress("Bootloader disconnected. Checking for the keyboard…")
    if updater.reconnect(snap):
        return folder, "Keyboard reconnected", "Type ajajaj to check both halves."
    return folder, "Reconnect unconfirmed", (
        "Check typing before continuing. Right-side detection requires Companion firmware on the left.")


def build_name(name):
    return name.removeprefix("prior-").removesuffix("-right").removesuffix("-left").replace("-", " ")


class FirmwareDialog(QDialog):
    progress = Signal(str)

    def __init__(self, parent, root=None, combo_type=QComboBox, auto_scan=False, action_button=QPushButton):
        super().__init__(parent)
        self.setObjectName("window")
        self.setWindowTitle("Hatsu  /  Firmware")
        self.setMinimumWidth(600)
        self.resize(630, 565)
        self.root = root or Path(QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.AppLocalDataLocation)) / "firmware-backups"
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.future = self.ready = self.local = None
        self.last_folder = None
        self.auto_scan = auto_scan
        self.waiting_for_drive = False
        self.arrival = QTimer(self)
        self.arrival.setSingleShot(True)
        self.arrival.timeout.connect(self.scan_arrival)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.finish)
        self.finished.connect(lambda _: self.pool.shutdown(wait=False, cancel_futures=True))

        main = QVBoxLayout(self)
        main.setContentsMargins(26,24,26,24)
        main.setSpacing(14)
        main.addWidget(label("HATSU     /     DIRECT", "accent"))
        main.addWidget(label("Firmware update", "title"))
        strip = QHBoxLayout()
        self.steps = [label(step, "tag") for step in STEPS]
        for item in self.steps:
            item.setWordWrap(False)
            strip.addWidget(item, 1)
        main.addLayout(strip)
        self.step_rail = ActivityRail(steps=len(STEPS))
        main.addWidget(self.step_rail)
        choose = QHBoxLayout()
        self.side = combo_type()
        self.side.setAccessibleName("Keyboard half")
        self.side.addItems(["Right", "Left"])
        self.source = combo_type()
        self.source.setAccessibleName("Firmware source")
        self.source.addItems([*updater.BUILDS, LOCAL, UNDO, VERIFY])
        choose.addWidget(self.side, 1)
        choose.addWidget(self.source, 3)
        main.addLayout(choose)
        panel = QFrame()
        panel.setObjectName("panel")
        body = QVBoxLayout(panel)
        body.setContentsMargins(20,18,20,18)
        body.setSpacing(10)
        self.head = label("", "title")
        self.details = label("")
        self.details.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.note = label("", "online")
        for item in [self.head, self.details, self.note]:
            body.addWidget(item)
        main.addWidget(panel, 1)
        self.bar = ActivityRail(steps=0, auto_run=True)
        policy = self.bar.sizePolicy()
        policy.setRetainSizeWhenHidden(True)
        self.bar.setSizePolicy(policy)
        self.bar.hide()
        main.addWidget(self.bar)
        main.addWidget(label("Keep USB connected during transfer. Local backups may contain Bluetooth pairing data."))
        foot = QHBoxLayout()
        self.open = button("Backups", self.open_backups)
        self.close_button = button("Close", self.reject)
        self.scan = button("Scan drive", self.scan_drive)
        self.commit = button("Install", self.write, "action", cls=action_button)
        foot.addWidget(self.open)
        foot.addStretch()
        for item in (self.close_button, self.scan, self.commit):
            foot.addWidget(item)
        main.addLayout(foot)
        self.progress.connect(self.note.setText)
        self.side.currentIndexChanged.connect(self.reset)
        self.source.currentIndexChanged.connect(self.reset)
        self.reset()

    def nativeEvent(self, event_type, message):
        # DBT_DEVICEARRIVAL. Mounting can lag the USB notification. Never auto-write.
        if sys.platform == "win32" and getattr(self, "auto_scan", False):
            from ctypes.wintypes import MSG
            msg = MSG.from_address(int(message))
            if msg.message == 0x219 and msg.wParam == 0x8000 and self.waiting_for_drive:
                self.arrival.start(1400)
        return super().nativeEvent(event_type, message)

    def scan_arrival(self):
        if (self.waiting_for_drive and self.isVisible() and not self.future and not self.ready
                and self.source.currentText() != LOCAL):
            self.scan_drive()

    def step(self, index):
        self.step_rail.set_step(index)
        for i, item in enumerate(self.steps):
            item.setObjectName("accent" if i == index else "stepdone" if i < index else "tag")
            item.style().unpolish(item)
            item.style().polish(item)

    def reset(self):
        wireless = self.source.currentText() == updater.WIRELESS_LABEL
        if wireless and self.side.currentIndex()!=1:
            self.side.setCurrentIndex(1)
            return
        self.arrival.stop()
        self.waiting_for_drive = True
        self.step(0)
        self.ready = None
        self.commit.hide()
        self.scan.show()
        self.scan.setText("Choose pair…" if self.source.currentText() == LOCAL else "Scan drive")
        right = self.side.currentIndex() == 0
        self.head.setText("Connect the " + self.side.currentText().lower() + " half")
        chord = "right Dot + backslash (\\)" if right else "left Dot + Esc"
        self.details.setText(
            f"Hold {chord} for three seconds, then release. On older builds, hold left Dot and tap "
            + ("I" if right else "E") + ".\n\nWait for AM_HATSU to appear. Keep only one half in bootloader mode.")
        self.note.setText("Once AM_HATSU is mounted, click Scan drive." if sys.platform != "win32" else
                          "From v1.1 RC1, choose Left only. From v1.0, start on the right." if right
                          else "Finish the right half first. Scanning only reads the drive.")
        if wireless:
            self.note.setText("Wireless editing on Windows. Keep the v1.1 right. Firmware updates always require USB.")

    def open_backups(self):
        directory = self.last_folder or self.root
        if directory.is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(directory)))
        else:
            self.note.setText("The first update creates this device’s backup folder.")

    def run(self, job, *args):
        if self.future:
            return
        # A returning USB keyboard also sends DBT_DEVICEARRIVAL. Keep the
        # transfer result until the user selects another operation or rescans.
        self.waiting_for_drive = False
        self.arrival.stop()
        self.writing = job is transfer
        self.bar.show()
        for widget in (self.close_button, self.open, self.scan, self.commit, self.source, self.side):
            widget.setEnabled(False)
        self.future = self.pool.submit(job, *args)
        self.timer.start(80)

    def scan_drive(self):
        if self.future:
            return
        self.arrival.stop()
        source = self.source.currentText()
        if source == LOCAL:
            folder = QFileDialog.getExistingDirectory(self, "Choose a recognized Direct pair folder")
            if not folder:
                return
            self.local = Path(folder)
        self.ready = None
        self.commit.hide()
        self.head.setText("Checking both images and the drive")
        self.details.setText("Matching the USB serial, installed application and selected half…")
        self.note.setText("No files have been written.")
        self.run(review, source, self.side.currentText().lower(), self.root, self.local)

    def write(self):
        if self.future or not self.ready:
            return
        snap, payload = self.ready
        self.ready = None
        self.step(2)
        self.head.setText("Updating the " + snap.side + " half")
        self.note.setText("Preparing backup…")
        self.run(transfer, snap, payload, self.root, self.progress.emit)

    def finish(self):
        if not self.future or not self.future.done():
            return
        self.timer.stop()
        job, self.future = self.future, None
        self.bar.hide()
        for widget in (self.close_button, self.open, self.scan, self.commit, self.source, self.side):
            widget.setEnabled(True)
        try:
            if self.writing:
                self.last_folder, title, note = job.result()
                self.step(3)
                self.head.setText(title)
                self.details.setText(note + "\n\nFor a full readback, choose Verify last transfer, enter the same bootloader again and scan. Restart the half after verification.")
                self.note.setText("Backup verified  /  " + self.last_folder.name)
                self.commit.hide()
                self.scan.setText("Scan again")
                return
            snap, payload, release, source = job.result()
            self.ready = snap, payload
            self.step(1)
            same = payload == snap.rollback
            self.head.setText("Last transfer verified" if self.source.currentText() == VERIFY else
                              "Installed image matches" if same else "Review " + snap.side + " update")
            self.details.setText(
                f"{snap.side.title()}   /   {snap.drive.path}   /   {snap.drive.serial}\n"
                f"Installed     {build_name(snap.label)}\nSelected     {build_name(release)}   ·   {source}\n"
                f"SHA-256     {updater.digest(payload)[:24]}…")
            self.note.setText(
                "Restart sends the identical application to exit the bootloader." if same else
                "This version lacks live Companion controls and local recovery holds." if "v1.0" in release else
                "A verified private backup will be saved before writing.")
            self.scan.setText("Rescan")
            self.commit.setText(("Restart " if same else "Restore " if self.source.currentText() == UNDO
                                 else "Install on ") + snap.side)
            self.commit.show()
        except Exception as exc:
            self.reset()
            self.waiting_for_drive = not self.writing
            self.head.setText("Check transfer" if self.writing else "Check failed")
            self.details.setText(str(exc))
            self.note.setText("Keep USB connected. No automatic retry." if self.writing else "This scan was read-only. Check your selection and scan again.")

    def reject(self):
        if not self.future:
            super().reject()

    def closeEvent(self, event):
        if self.future:
            event.ignore()
        else:
            super().closeEvent(event)
