"""Hatsu desktop companion for Windows, Linux and macOS."""
import json
import sys
import time
from math import ceil
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QPixmap, QColor, QPainter, QPolygon, QPen, QPainterPath
from PySide6.QtCore import QPoint, QPointF
from PySide6.QtWidgets import (
    QApplication, QWidget, QHBoxLayout, QVBoxLayout, QLabel, QPushButton, QFrame,
    QComboBox, QButtonGroup, QStackedWidget, QFileDialog, QMessageBox, QSizePolicy,
)
import device
import unlock
from board import Board, PALETTES, TINTS
from layout import legends
from battery import BatteryWindow, readings
from motion import ActionButton, ActivityRail, AnimatedStack, SegmentedBar, StatusBeacon

HERE = Path(__file__).resolve().parent
FW = HERE / "firmware" if getattr(sys, "frozen", False) else HERE.parent / "firmware"
BASE = FW / "releases" / "v1.0"
sys.path.insert(0, str(BASE))
sys.path.insert(0, str(FW))
from check import verify_pair, PAIR
from preflight import identify, export_data
from firmware_dialog import FirmwareDialog
import updater
from editor import Editor
from app_profiles import ProfilesDialog
from receiver_panel import ReceiverPanel
from keymap import profile as layout_profile

HOSTS = ("USB", "Bluetooth 1", "Bluetooth 2", "Bluetooth 3")


def text(value, style="", wrap=False):
    w = QLabel(value)
    w.setTextFormat(Qt.TextFormat.PlainText)
    w.setObjectName(style)
    w.setWordWrap(wrap)
    return w


def button(caption, action=None, style=""):
    w = ActionButton(caption) if style == "action" else QPushButton(caption)
    w.setObjectName(style)
    w.setCursor(Qt.CursorShape.PointingHandCursor)
    if action:
        w.clicked.connect(action)
    return w


def row(parent, space=9):
    r = QHBoxLayout()
    r.setSpacing(space)
    parent.addLayout(r)
    return r


def box(parent, style="panel", stretch=0, margin=22):
    frame = QFrame()
    frame.setObjectName(style)
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(margin, margin, margin, margin)
    layout.setSpacing(12)
    parent.addWidget(frame, stretch)
    return layout


def divider(parent):
    frame = QFrame()
    frame.setObjectName("rule")
    parent.addWidget(frame)


def tabs(parent, names, callback):
    bar = SegmentedBar(names, callback)
    parent.addWidget(bar)
    return bar.group


class Choice(QComboBox):
    def paintEvent(self,event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor("#9df8e6" if self.isEnabled() else "#5d686a"), 1.5))
        x,y = self.width()-16,self.height()//2
        p.drawPolyline(QPolygon([QPoint(x-4,y-2),QPoint(x,y+2),QPoint(x+4,y-2)]))
        p.end()


def combo(parent, title, items):
    w = Choice()
    w.addItems(items)
    w.setAccessibleName(title)
    r = row(parent)
    r.addWidget(text(title,"small"),1)
    w.setMinimumWidth(154)
    r.addWidget(w)
    return w


def scan(profile=None, diagnostics=False, expected=None):
    present, port, vendor = device.controller()
    if (profile is not None or expected is not None) and (not vendor or (present, vendor) != expected):
        raise ValueError("Controller changed. Refresh and review settings before applying.")
    return present, port, vendor, device.exchange(vendor,profile,diagnostics) if vendor else None


def inspect_backup(path):
    if Path(path).stat().st_size != 3728 * 512:
        raise ValueError("Choose an unmodified AM_HATSU CURRENT.UF2 export.")
    side, name = identify(export_data(Path(path).read_bytes()), verify_pair(BASE))
    return f"{side.title()} half   /   {name}"


class Window(QWidget):
    def __init__(self, poll=True):
        super().__init__()
        self.setWindowTitle("Hatsu  /  Companion")
        self.setObjectName("window")
        self.resize(1200,780)
        self.setMinimumSize(1030,720)
        theme = (HERE/"theme.qss").read_text(encoding="utf8")
        if sys.platform != "win32":
            from PySide6.QtGui import QFontDatabase
            fixed = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont).family()
            theme = theme.replace('font-family:"Segoe UI";', '').replace('Consolas', f'"{fixed}"')
        self.setStyleSheet(theme)
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.pending = self.port = self.snapshot = self.live = None
        self.verified = None
        self.dirty = False
        self.loading = False
        self.tints = [0]*4
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Edge-to-edge pure-black top navigation bar matching site/style.css header
        hdr = QFrame()
        hdr.setObjectName("header")
        hdr_col = QVBoxLayout(hdr)
        hdr_col.setContentsMargins(0, 0, 0, 0)
        hdr_col.setSpacing(0)
        head = QHBoxLayout()
        head.setContentsMargins(28, 13, 28, 11)
        head.setSpacing(14)
        mark = QLabel()
        mark.setPixmap(mark_pixmap(34, 27))
        head.addWidget(mark)
        head.addWidget(text("MiaoBreak", "logo"))
        head.addWidget(text("—   AM HATSU  /  COMPANION", "accent"))
        head.addStretch()
        status_row = QHBoxLayout()
        status_row.setContentsMargins(0, 0, 0, 0)
        status_row.setSpacing(6)
        self.beacon = StatusBeacon()
        status_row.addWidget(self.beacon)
        self.usb = text("Checking connection…" if poll else "Offline preview", "small")
        self.usb.setMinimumWidth(160)
        self.usb.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        status_row.addWidget(self.usb)
        head.addLayout(status_row)
        head.addWidget(button("Refresh", self.refresh))
        hdr_col.addLayout(head)
        self.activity = ActivityRail(steps=0, auto_run=False)
        hdr_col.addWidget(self.activity)
        root.addWidget(hdr)

        content = QVBoxLayout()
        content.setContentsMargins(28, 20, 28, 18)
        content.setSpacing(16)
        root.addLayout(content, 1)

        body = row(content, 16)
        left = QVBoxLayout()
        left.setSpacing(14)
        body.addLayout(left, 1)
        view = box(left, "surface", 1, margin=20)
        h = row(view)
        self.source = text("——   ENHANCED  /  REFERENCE", "accent")
        h.addWidget(self.source)
        h.addStretch()
        h.addWidget(button("Edit keymap", self.open_editor, "action"))
        self.board = Board()
        self.layers = tabs(h, ["Base", "Fn", "Dot"], self.layer)
        view.addWidget(self.board, 1)
        self.hint = text("Click a key to inspect its layers or trigger a reactive preview.", "small")
        self.board.picked.connect(self.hint.setText)
        view.addWidget(self.hint)
        divider(view)
        bar = row(view)
        self.swatch = text("")
        self.swatch.setFixedSize(56, 3)
        bar.addWidget(self.swatch)
        self.effect = text("", "small")
        bar.addWidget(self.effect)
        bar.addStretch()
        bar.addWidget(text("LIGHTING PREVIEW", "tag"))
        metrics = box(left, margin=18)
        stats = row(metrics, 22)
        self.readouts = []
        self.headings = []
        self.controller = (None, None)
        for title in ("LEFT BATTERY", "RIGHT BATTERY", "SPLIT LINK", "STUDIO"):
            column = QVBoxLayout()
            column.setSpacing(5)
            stats.addLayout(column, 1)
            self.headings.append(text(title, "tag"))
            column.addWidget(self.headings[-1])
            field = text("—", "metric")
            self.readouts.append(field)
            column.addWidget(field)
        divider(metrics)
        self.note = text("Use Dot + P on v1.0 to see both battery levels.", "small", True)
        lower = row(metrics)
        lower.addWidget(self.note, 1)
        self.details = button("Battery details", self.open_battery)
        lower.addWidget(self.details)
        self.battery = BatteryWindow(self, combo_type=Choice)
        self.receiver_panel = ReceiverPanel(self, combo_type=Choice)
        self.app_profiles = ProfilesDialog(self, combo_type=Choice)
        right = box(body, margin=20)
        right.setSpacing(10)
        right.parentWidget().setFixedWidth(374)
        self.pages = AnimatedStack()
        self.nav = tabs(right, ["Device", "Lighting", "Recovery"], self.pages.setCurrentIndex)
        right.addWidget(self.pages, 1)
        dev = self.page("Device")
        lights = self.page("Lighting")
        self.mode = combo(lights,"Effect",device.MODES.values())
        self.bright = combo(lights,"Brightness",["100%","75%","50%","25%"])
        self.speed = combo(lights,"Speed",["Normal","Fast","Slow"])
        divider(lights)
        self.palette = combo(lights,"Bar palette",["Jade","Sunset","Glacier"])
        self.slot = combo(lights,"Output",HOSTS)
        self.tint = combo(lights,"Bar color",["Palette default","Red","Orange","Yellow","Green","Cyan","Blue","Magenta","White"])
        colors = row(lights,6)
        self.colors = []
        for i, name in enumerate(HOSTS):
            b = button("",lambda checked=False, i=i:self.slot.setCurrentIndex(i))
            b.setFixedHeight(14)
            b.setToolTip(name)
            b.setAccessibleName(name)
            colors.addWidget(b,1)
            self.colors.append(b)
        lights.addStretch()
        files = row(lights)
        files.addWidget(button("Load profile",self.load_file))
        files.addWidget(button("Save profile",self.save_file))
        lights.addWidget(button("Show v1.0 key sequence",self.instructions))
        self.connection = text("Waiting for Hatsu Left or Receiver.","small",True)
        dev.addWidget(self.connection)
        self.sleep = combo(dev,"Deep sleep",[f"{m} minutes" for m in device.SLEEP])
        dev.addWidget(text("Tap a key on each sleeping half to wake it. USB prevents sleep on the connected half.","small",True))
        divider(dev)
        dev.addWidget(text("Studio layout","title"))
        dev.addWidget(text("Close ZMK Studio before reading your layout. Companion will prompt you if the keyboard is locked.","small",True))
        self.read = button("Read layout",self.read_layout)
        self.export = button("Export layout JSON",self.export_layout)
        self.export.setEnabled(False)
        dev.addWidget(self.read)
        dev.addWidget(self.export)
        dev.addWidget(button("Edit keymap",self.open_editor,"action"))
        self.profile_button = button("App profiles", self.show_profiles)
        dev.addWidget(self.profile_button)
        dev.addStretch()
        rec = self.page("Recovery")
        rec.addWidget(text("DIRECT    /    FIRMWARE","accent"))
        rec.addWidget(text("Update one half at a time or restore an earlier build. Companion verifies a private backup before writing.","small",True))
        self.update_button = button("Update firmware",self.open_updater,"action")
        rec.addWidget(self.update_button)
        divider(rec)
        rec.addWidget(text("V1.0    /    BASELINE","tag"))
        rec.addWidget(button("Verify baseline",self.verify))
        rec.addWidget(button("Identify CURRENT.UF2",self.identify))
        rec.addWidget(button("Back up bootloader export",self.backup))
        rec.addWidget(button("Open recovery folder",self.open_baseline))
        divider(rec)
        rec.addWidget(text("Dot + E / I      Bootloader, left / right\nDot + W / O   Restart, left / right","small"))
        rec.addStretch()
        divider(right)
        self.guidance = text("Preview only until a compatible device connects.","small",True)
        self.guidance.setMinimumHeight(39)
        right.addWidget(self.guidance)
        r = row(right)
        self.revert = button("Revert",self.reset)
        self.apply = button("Apply to Hatsu",self.write_settings,"action")
        self.apply.setEnabled(False)
        r.addWidget(self.revert)
        r.addWidget(self.apply,1)
        ftr = QFrame()
        ftr.setObjectName("footerbar")
        footer = QHBoxLayout(ftr)
        footer.setContentsMargins(28, 10, 28, 10)
        self.message = text("Ready", "small")
        self.message.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        footer.addWidget(self.message, 1)
        self.version = text("AM HATSU  /  52 KEYS  ·  0.7.0", "tag")
        footer.addWidget(self.version)
        root.addWidget(ftr)
        for control in (self.mode,self.bright,self.speed,self.palette,self.tint,self.sleep):
            control.currentIndexChanged.connect(self.edit)
        self.slot.currentIndexChanged.connect(self.change_slot)
        self.show_profile(device.DEFAULT)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(100)
        self.auto = QTimer(self)
        self.auto.timeout.connect(lambda: self.refresh(background=True))
        if poll:
            self.auto.start(3500)
            self.refresh()
        else:
            self.beacon.set_state("offline")

    def page(self,title):
        page = QWidget()
        self.pages.addWidget(page)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0,4,0,0)
        layout.setSpacing(8)
        layout.addWidget(text(title,"title"))
        return layout

    def layer(self,index):
        self.board.set_layer(index)

    def edit(self):
        if self.loading:
            return
        self.verified = None
        self.tints[self.slot.currentIndex()] = self.tint.currentIndex()
        self.dirty = True
        self.preview()
        if not self.saving():
            self.save_status("Preview changed. Apply to update the keyboard.")

    def change_slot(self,index):
        self.tint.blockSignals(True)
        self.tint.setCurrentIndex(self.tints[index])
        self.tint.blockSignals(False)
        self.preview()

    def preview(self):
        m = list(device.MODES)[self.mode.currentIndex()]
        pal = self.palette.currentIndex()
        word = m<<16 | self.bright.currentIndex()<<20 | self.speed.currentIndex()<<22 | pal<<24
        word |= sum(v << (4*i) for i,v in enumerate(self.tints))
        self.board.profile = device.validate(word,self.sleep.currentIndex())
        slot = self.slot.currentIndex()
        self.board.slot = slot
        for i,b in enumerate(self.colors):
            color = TINTS[self.tints[i]-1] if self.tints[i] else PALETTES[pal][i]
            border = "#9df8e6" if i == slot else color
            b.setStyleSheet(f"background:{color};border:2px solid {border};border-radius:0px;padding:0;")
            if i == slot:
                self.swatch.setStyleSheet(f"background:{color if m!=5 else '#303738'};border-radius:0px;")
        self.effect.setText(f"{device.MODES[m]}    /    {HOSTS[slot]}    /    {self.bright.currentText()}")
        self.board.wake()

    def show_profile(self, profile):
        word,index = device.validate(*profile)
        self.loading = True
        self.tints = [word >> i & 15 for i in (0,4,8,12)]
        self.mode.setCurrentIndex(list(device.MODES).index(word>>16 & 15))
        self.speed.setCurrentIndex(word>>22 & 3)
        self.bright.setCurrentIndex(word>>20 & 3)
        self.palette.setCurrentIndex(word>>24)
        self.sleep.setCurrentIndex(index)
        self.tint.setCurrentIndex(self.tints[self.slot.currentIndex()])
        self.loading = False
        self.preview()

    def reset(self):
        self.show_profile(self.live["profile"] if self.live else device.DEFAULT)
        self.dirty = False
        self.message.setText("Restored the device values." if self.live else "Reset the preview.")

    def save_json(self, title, name, data):
        file,_ = QFileDialog.getSaveFileName(self,title,name,"JSON (*.json)")
        if file:
            try:
                Path(file).write_text(json.dumps(data,indent=2),encoding="utf8")
                self.message.setText(f"Saved {Path(file).name}")
            except OSError as e:
                self.error(e)

    def save_file(self):
        self.save_json("Save profile","Hatsu.json",dict(format="hatsu.profile.1",profile=self.board.profile))

    def instructions(self):
        word,index = self.board.profile
        keys = {3:"",4:"J",5:"K",10:"M",11:"comma",12:"period",13:"slash"}
        steps = ["Q   •   Reset lighting, including all host colors"]
        for key,count in (("T",word>>24),("Y",word>>22 & 3),("[",word>>20 & 3),
                          (keys[word>>16 & 15],1)):
            if key and count:
                steps.append(f"{key}   ×   {count}")
        for i,count in enumerate(self.tints):
            if count:
                steps.append(f"With {HOSTS[i]} active, tap R   ×   {count}")
        message = ("This guide starts by clearing your lighting presets. "
                   "It leaves bindings and pairings alone.\n\nHold Dot for each shortcut.\n\n"
                   + "\n".join(steps) + "\n\nWait three seconds for the keyboard to save.")
        if index:
            message += "\nSleep stays at 15 minutes on v1.0."
        QMessageBox.information(self,"Set lighting with the keyboard",message)

    def export_layout(self):
        if self.snapshot:
            self.save_json("Export layout","Hatsu-layout.json",layout_profile(self.snapshot))

    def open_editor(self):
        if self.pending and self.pending[0] != "scan":
            self.message.setText("Finish the current operation before editing the keymap.")
            return
        polling = self.auto.isActive()
        # Receiver scans and editor jobs share one worker and cannot overlap.
        if self.controller[0] != device.RECEIVER:
            self.auto.stop()
        dialog = Editor(self, layer=self.board.layer)
        try:
            dialog.exec()
            if dialog.confirmed:
                self.snapshot = dialog.confirmed
                self.board.labels = legends(self.snapshot)
                self.board.wake()
                self.source.setText("STUDIO   /   SNAPSHOT")
                self.export.setEnabled(True)
        finally:
            dialog.deleteLater()
            if polling:
                self.auto.start(3500)
                self.refresh()

    def load_file(self):
        file,_ = QFileDialog.getOpenFileName(self,"Load profile","","JSON (*.json)")
        if not file:
            return
        try:
            if Path(file).stat().st_size > 16384:
                raise ValueError("Profile file is too large.")
            data = json.loads(Path(file).read_text(encoding="utf8"))
            if not isinstance(data,dict) or data.get("format")!="hatsu.profile.1" or not isinstance(data.get("profile"),list):
                raise ValueError("Choose a Hatsu lighting profile.")
            self.show_profile(data["profile"])
            self.verified = None
            self.dirty = True
            if not self.saving():
                self.save_status("Profile loaded. Apply to update the keyboard.")
            self.message.setText("Profile loaded in preview.")
        except (ValueError,OSError,TypeError,RecursionError) as e:
            self.error(e)

    def error(self,e):
        self.message.setText(str(e))
        QMessageBox.warning(self,"Hatsu",str(e))

    def verify(self):
        try:
            verify_pair(BASE)
            self.message.setText("Both v1.0 images match their release hashes and pass UF2 checks.")
            return True
        except (OSError,ValueError) as e:
            self.error(e)
            return False

    def open_baseline(self):
        if self.verify():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(BASE)))

    def identify(self):
        file,_ = QFileDialog.getOpenFileName(self,"Identify backup","","Bootloader export (*.uf2 *.UF2)")
        if file:
            try:
                self.message.setText(inspect_backup(file))
            except (OSError,ValueError) as e:
                self.error(e)

    def backup(self):
        file,_ = QFileDialog.getOpenFileName(self,"Choose the bootloader CURRENT.UF2","","Bootloader export (*.uf2 *.UF2)")
        if not file:
            return
        try:
            source = Path(file)
            if source.name.upper() != "CURRENT.UF2" or source.stat().st_size != 3728 * 512:
                raise ValueError("Choose a Hatsu bootloader export.")
            raw = source.read_bytes()
            data = export_data(raw)
            try:
                side,_ = identify(data,verify_pair(BASE))
            except ValueError:
                side = "unidentified"
            folder = QFileDialog.getExistingDirectory(self,"Select a private local folder")
            if not folder:
                return
            from datetime import datetime
            target = Path(folder).resolve()
            if any((p / "INFO_UF2.TXT").exists() or (p / "CURRENT.UF2").exists()
                   for p in (target, *target.parents)):
                raise ValueError("Choose a private folder outside the bootloader drive.")
            dest = target / f"Hatsu-{side}-{datetime.now():%Y%m%d-%H%M%S}"
            dest.mkdir(mode=0o700)
            copy = dest / "CURRENT.UF2"
            copy.write_bytes(raw)
            if copy.read_bytes() != raw:
                raise IOError("Backup verification failed.")
            self.message.setText(f"Verified private copy in {dest.name}. Keep this file off shared drives.")
        except (OSError,ValueError) as e:
            self.error(e)

    def open_updater(self):
        if self.pending and self.pending[0] != "scan":
            self.message.setText("Finish the current operation before opening the updater.")
            return
        polling = self.auto.isActive()
        self.auto.stop()
        dialog = FirmwareDialog(self, combo_type=Choice, auto_scan=True, action_button=ActionButton)
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()
            if polling:
                self.auto.start(3500)
                self.refresh()

    def open_battery(self):
        panel = self.receiver_panel if self.controller[0] == device.RECEIVER else self.battery
        panel.show()
        panel.raise_()
        panel.activateWindow()
        self.refresh()

    def show_profiles(self):
        self.app_profiles.show()
        self.app_profiles.raise_()
        self.app_profiles.activateWindow()

    def refresh(self, background=False):
        if not self.pending:
            if not background:
                self.activity.set_active(True)
            if not background and self.live is None:
                self.beacon.set_state("scanning")
            self.pending = "scan",self.pool.submit(scan,None,self.battery.isVisible())

    def read_layout(self):
        if not self.port:
            self.message.setText("Connect Hatsu Left or the receiver and refresh.")
        elif self.pending:
            self.message.setText("Checking the keyboard. Try again in a moment.")
        else:
            self.message.setText("Reading Studio layout…")
            self.activity.set_active(True)
            self.pending = "read",self.pool.submit(device.read_layout,self.endpoint())

    def endpoint(self):
        return self.controller[0], self.port, self.controller[1]

    def request_unlock(self, reading=False):
        polling = self.auto.isActive()
        self.auto.stop()
        self.readouts[3].setText("Locked")
        if self.live:
            self.live["unlocked"] = False
            self.apply.setText("Unlock Hatsu")
            self.apply.setEnabled(self.live["split"])
            self.guidance.setText("Unlock to apply your changes.")
        try:
            if not unlock.guide(self, self.endpoint()):
                self.message.setText("Unlock canceled. No changes sent.")
            elif reading:
                self.activity.set_active(True)
                self.pending = "retry_read", self.pool.submit(device.read_layout, self.endpoint())
            else:
                self.message.setText("Unlocked. Review your changes and click Apply to Hatsu.")
                self.refresh()
        finally:
            if polling:
                self.auto.start()

    def saving(self):
        return self.pending and self.pending[0] in ("write", "countdown", "verify")

    def save_status(self, label, color="#9df8e6"):
        self.guidance.setStyleSheet(f"color:{color}")
        self.guidance.setText(label)

    def write_settings(self):
        if self.pending:
            self.message.setText("Keyboard busy. Try again in a moment.")
            return
        if not self.live:
            return
        if not self.live["unlocked"]:
            self.request_unlock()
            return
        self.sent = self.board.profile
        self.verified = None
        self.save_status("Sending lighting and sleep settings…")
        self.apply.setText("Sending…")
        self.message.setText("Keep the keyboard connected.")
        self.activity.set_active(True)
        self.pending = "write",self.pool.submit(scan,self.sent,False,self.controller)
        self.apply.setEnabled(False)

    def tick(self):
        if self.pending and self.pending[0] == "countdown":
            remaining = ceil(self.pending[1] - time.monotonic())
            if remaining > 0:
                self.apply.setText(f"Saving · {remaining} s")
                self.save_status(f"Settings applied. Checking in {remaining} s…")
            else:
                self.apply.setText("Verifying…")
                self.save_status("Reading settings back from the keyboard…")
                self.pending = "verify", self.pool.submit(scan, None, False, self.controller)
            return
        if not self.pending or not self.pending[1].done():
            return
        kind, job = self.pending
        self.pending = None
        self.activity.set_active(False)
        try:
            value = job.result()
            if kind in ("read", "retry_read"):
                labels = legends(value)
                if len(labels) < 3:
                    raise ValueError("This layout needs three layers.")
                self.snapshot = value
                self.board.labels = labels
                self.board.wake()
                self.source.setText("STUDIO   /   SNAPSHOT")
                self.export.setEnabled(True)
                self.readouts[3].setText("Read OK")
                self.message.setText("Read all 52 positions per layer. The Studio port is free.")
                if kind == "retry_read":
                    self.refresh()
                return
            connected,port,vendor,state = value
            if kind in ("write", "verify"):
                if not state or state["profile"] != self.sent or self.controller != (connected, vendor):
                    raise ValueError("Settings did not match. Refresh and review before applying again.")
                if kind == "write":
                    self.pending = "countdown", time.monotonic() + 3
                    self.activity.set_active(True)
                    self.tick()
                    return
                self.apply.setText("Apply to Hatsu")
                self.dirty = self.board.profile != self.sent
                self.verified = (self.controller, self.sent)
                self.message.setText("Keyboard settings verified." + (" New preview edits are still unsaved." if self.dirty else ""))
            bluetooth = bool(port and port.startswith(device.wireless.PREFIX))
            transport = "Bluetooth" if bluetooth else "USB"
            receiver = connected == device.RECEIVER
            self.version.setText("HATSU RECEIVER  /  0.7.0" if receiver else "AM HATSU  /  52 KEYS  ·  0.7.0")
            first = self.live is None or self.controller != (connected, vendor)
            self.controller = connected, vendor
            self.details.setText("Battery & radio" if receiver else "Battery details")
            self.receiver_panel.observe(state if receiver else None, vendor if receiver else None)
            self.update_button.setEnabled(not receiver)
            self.headings[0].setText("SLOT 1 BATTERY" if receiver else "LEFT BATTERY")
            self.headings[1].setText("SLOT 2 BATTERY" if receiver else "RIGHT BATTERY")
            if receiver:
                self.battery.hide()
            self.port,self.live = port,state
            if self.auto.isActive():
                self.auto.setInterval(10000 if bluetooth and not self.battery.isVisible() else 3500)
            if self.battery.isVisible() and kind == "scan":
                self.battery.display(state)
            self.beacon.set_state("connected" if connected else "offline")
            self.usb.setText(f"{connected}   /   {transport}" if connected else "Offline preview")
            self.usb.setStyleSheet("color:#9df8e6" if connected else "color:#8f9e9f")
            self.read.setEnabled(bool(port))
            self.apply.setText("Unlock Hatsu" if state and not state["unlocked"] else "Apply to Hatsu")
            self.apply.setEnabled(bool(state and state["split"]))
            self.connection.setText((connected + "     /     " + (transport if bluetooth else (port or "USB")) + ("     /     Live" if state else "     /     Studio only")) if connected else "Connect the receiver or Hatsu Left by USB, or pair Hatsu Left over Bluetooth on Windows.")
            if state:
                if not self.dirty and self.board.profile != state["profile"]:
                    self.show_profile(state["profile"])
                if first:
                    self.slot.setCurrentIndex(state["host"])
                pct = lambda n:f"{n}%" if n <= 100 else "—"
                zero = not receiver and state["split"] and state["right"] == 0
                pair = readings(state)
                if "samples" in state or state.get("report_error"):
                    zero = False
                    levels = ["—" if s[0] is None else f"{s[0]:.1f}%" for s in pair]
                else:
                    levels = [pct(state["left"]),"0% ?" if zero else pct(state["right"])]
                partial = receiver and any(state.get("radio", {}).get("links", ()))
                values = [*levels,"Linked" if state["split"] else "1 of 2" if partial else "Offline",
                          "Unlocked" if state["unlocked"] else "Locked"]
                self.note.setText("Last reported levels in pairing order." if receiver else
                                  "Right 0% is unconfirmed. Check Battery details." if zero else
                                  f"Output   {HOSTS[state['host']]}      /      Last reported levels.")
                self.guidance.setStyleSheet("")
                self.guidance.setText("Wake both halves." if not state["split"] else
                                      "Apply saves lighting and sleep settings." if state["unlocked"] else
                                      "Press Dot + U to unlock changes.")
                if self.verified != (self.controller, state["profile"]):
                    self.verified = None
                elif state["split"] and not self.dirty:
                    word, interval = state["profile"]
                    suffix = "" if state["unlocked"] else "\nPress Dot + U to unlock changes."
                    self.save_status(f"✓ Verified on keyboard  ·  {device.MODES[word >> 16 & 15]}  ·  {device.SLEEP[interval]} min{suffix}")
                elif self.dirty and state["split"] and state["unlocked"]:
                    self.save_status("Preview changed. Apply to update the keyboard.")
            else:
                self.verified = None
                self.guidance.setStyleSheet("")
                values = ["—","—","—","Read OK" if self.snapshot else "—"]
                self.note.setText("Use Dot + P for battery colors. Live percentages require companion firmware.")
                self.guidance.setText("Preview only. Live settings require companion firmware." if connected else "Offline preview. Profiles can be saved locally.")
            for widget,label in zip(self.readouts,values):
                widget.setText(label)
        except device.UnlockRequired:
            if kind == "retry_read":
                self.message.setText("Still locked. Check your output and read again.")
            else:
                self.request_unlock(reading=kind == "read")
        except Exception as e:
            self.verified = None
            if kind in ("write", "verify"):
                self.apply.setText("Apply to Hatsu")
                self.dirty = True
                self.save_status("Save unconfirmed. Refresh to check the keyboard.", "#f5c26b")
            elif kind == "scan":
                self.save_status("Connection unavailable. Refresh to check settings.", "#f5c26b")
            if kind not in ("read", "retry_read"):
                self.receiver_panel.observe(None, None)
                self.port = None
                self.read.setEnabled(False)
                if self.battery.isVisible():
                    self.battery.display(None)
                self.apply.setEnabled(False)
                self.live = None
                self.beacon.set_state("error")
                self.usb.setText("Check connection")
                self.usb.setStyleSheet("color:#f5c26b")
                for label in self.readouts:
                    label.setText("—")
            self.message.setText(str(e))
            if kind != "scan":
                self.error(e)

    def closeEvent(self,event):
        self.auto.stop()
        self.timer.stop()
        if self.pending and isinstance(self.pending[1], Future):
            self.pending[1].cancel()
        self.receiver_panel.shutdown()
        self.app_profiles.shutdown()
        # Let the final receiver profile clear run after any in-flight HID operation.
        self.pool.shutdown(wait=False)
        super().closeEvent(event)


def draw_hatsu_mark(p, rect):
    """Draw the twin-half Hatsu silhouette from site/mark.svg in Hatsu mint."""
    p.save()
    p.translate(rect.left(), rect.top())
    p.scale(rect.width() / 40.0, rect.height() / 32.0)
    path = QPainterPath()
    # Left sculpted half
    path.moveTo(1, 9)
    path.quadTo(1, 7, 3, 6)
    path.lineTo(15, 2)
    path.quadTo(18, 1, 18, 4)
    path.lineTo(18, 17)
    path.lineTo(12, 28)
    path.quadTo(11, 30, 9, 28)
    path.lineTo(1, 21)
    path.closeSubpath()
    # Right sculpted half
    path.moveTo(39, 9)
    path.quadTo(39, 7, 37, 6)
    path.lineTo(25, 2)
    path.quadTo(22, 1, 22, 4)
    path.lineTo(22, 17)
    path.lineTo(28, 28)
    path.quadTo(29, 30, 31, 28)
    path.lineTo(39, 21)
    path.closeSubpath()
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#9df8e6"))
    p.drawPath(path)
    p.setPen(QPen(QColor("#101516"), 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
    p.drawLine(QPointF(14, 7), QPointF(14, 16))
    p.drawLine(QPointF(26, 7), QPointF(26, 16))
    p.restore()


def mark_pixmap(w=34, h=27):
    pix = QPixmap(w, h)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    draw_hatsu_mark(p, pix.rect())
    p.end()
    return pix


def icon():
    pix = QPixmap(96, 96)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor("#303738"), 2))
    p.setBrush(QColor("#020303"))
    # Subtle chamfered square badge matching Hatsu industrial aesthetic
    p.drawPolygon(QPolygon([QPoint(2, 2), QPoint(94, 2), QPoint(94, 80), QPoint(80, 94), QPoint(2, 94)]))
    from PySide6.QtCore import QRectF
    draw_hatsu_mark(p, QRectF(12, 19, 72, 58))
    p.end()
    return QIcon(pix)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setApplicationName("Hatsu Companion")
    app.setApplicationVersion("0.7.0")
    app.setStyle("Fusion")
    app.setWindowIcon(icon())
    if "--self-test" in sys.argv:
        if sys.platform == "win32":
            device.wireless.runtime_check()
        from PySide6.QtCore import QStandardPaths
        QStandardPaths.setTestModeEnabled(True)
        verify_pair(BASE)
        for release in updater.BUILDS:
            for side, raw in updater.bundled(release).items():
                updater.exact(raw, side)
        window = Window(False)
        window.timer.stop()
        window.battery.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        window.show()
        app.processEvents()
        guide = unlock.UnlockDialog(window, (device.RECEIVER, None, None))
        guide.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        guide.show()
        guide.poll.stop()  # Keep the packaged self-test offline.
        if guide.grab().isNull() or guide.job is not None:
            raise RuntimeError("Unlock guide did not render offline")
        guide.reject()
        editor = Editor(window)
        editor.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        editor.show()
        editor.swap(13,19)
        editor.layers.group.button(2).click()
        app.processEvents()
        if editor.grab().isNull() or editor.apply.isEnabled():
            raise RuntimeError("Offline keymap editor failed")
        editor.undo.click()
        from action_editor import ActionsDialog
        import actions
        panel = ActionsDialog(editor)
        panel.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        panel.show()
        for i in range(4):
            panel.tabs.group.button(i).click()
            app.processEvents()
            if panel.stack.currentIndex()!=i or panel.grab().isNull() or panel.values()!=actions.blank():
                raise RuntimeError("Advanced actions failed")
        panel.reject()
        editor.reject()
        window.battery.show()
        window.battery.display(None)
        dialog = FirmwareDialog(window, combo_type=Choice, action_button=ActionButton)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        dialog.show()
        app.processEvents()
        if dialog.grab().isNull():
            raise RuntimeError("Updater did not render")
        dialog.reject()
        if window.battery.grab().isNull():
            raise RuntimeError("Diagnostics did not render")
        for panel in (window.receiver_panel, window.app_profiles):
            panel.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
            panel.show()
            app.processEvents()
            if panel.grab().isNull():
                raise RuntimeError("Receiver tools did not render")
            panel.close()
        window.battery.close()
        for page in range(3):
            window.nav.button(page).click()
            app.processEvents()
            if window.grab().isNull():
                raise RuntimeError("Window did not render")
        window.close()
        sys.exit(0)
    window = Window()
    window.show()
    if "--battery" in sys.argv:
        window.open_battery()
    sys.exit(app.exec())
