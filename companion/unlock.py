"""A physical unlock gesture. Only the controller can confirm success."""
import time
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QDialog, QFrame, QHBoxLayout, QVBoxLayout

import device
from firmware_dialog import label, button
from unlock_animation import UnlockAnimation


def probe(expected):
    """Read only lock state, including on older Studio-only controllers."""
    name, port, path = actual = device.controller()
    if not name or any(a is not None and a != b for a, b in zip(expected, actual)):
        raise ValueError("Reconnect the original controller to continue.")
    if path:
        state = device.exchange(path)
        return state["unlocked"], state["split"]
    if not port:
        raise ValueError("Reconnect the keyboard and close ZMK Studio.")
    with device.studio_port(port) as stream:
        time.sleep(.15)
        session = device.Session(stream)
        if dict(device.fields(session.query(3, 1)))[1].decode() != name:
            raise ValueError("Unexpected Studio device.")
        return session.query(3, 2) == 1, None


class UnlockDialog(QDialog):
    def __init__(self, parent, endpoint):
        super().__init__(parent)
        self.pool = parent.pool
        self.endpoint = endpoint
        name, port, _ = endpoint
        self.bluetooth = bool(port and port.startswith(device.wireless.PREFIX))
        self.job = None
        self.setObjectName("window")
        self.setWindowTitle("Hatsu  /  Unlock")
        self.setMinimumWidth(560)
        self.resize(644, 500)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(12)
        top = QHBoxLayout()
        layout.addLayout(top)
        self.heading = label("Unlock Hatsu", "title")
        top.addWidget(self.heading, 1)
        transport = "RECEIVER" if name == device.RECEIVER else "BLUETOOTH" if self.bluetooth else "USB"
        badge = label(transport, "accent")
        badge.setWordWrap(False)
        top.addWidget(badge)
        self.instruction = label("Hold Dot on the left thumb cluster, tap U, then release both keys.")
        layout.addWidget(self.instruction)
        surface = QFrame()
        surface.setObjectName("surface")
        body = QVBoxLayout(surface)
        body.setContentsMargins(1, 1, 1, 1)
        self.animation = UnlockAnimation(surface)
        self.animation.setMinimumHeight(300)
        body.addWidget(self.animation)
        layout.addWidget(surface, 1)
        foot = QHBoxLayout()
        layout.addLayout(foot)
        self.status = label("Waiting for Dot + U on your Hatsu…")
        self.status.setMinimumHeight(38)
        foot.addWidget(self.status, 1)
        self.cancel = button("Cancel", self.reject)
        foot.addWidget(self.cancel)
        self.poll = QTimer(self)
        self.poll.setSingleShot(True)
        self.poll.timeout.connect(self.check)
        self.dismiss = QTimer(self)
        self.dismiss.setSingleShot(True)
        self.dismiss.timeout.connect(self.accept)

    def showEvent(self, event):
        super().showEvent(event)
        self.started = time.monotonic()
        self.poll.start(0)

    def done(self, result):
        self.poll.stop()
        self.dismiss.stop()
        if self.job is not None:
            self.job.cancel()
        super().done(result)

    def check(self):
        if self.job is None:
            self.job = self.pool.submit(probe, self.endpoint)
        if not self.job.done():
            self.poll.start(50)
            return
        job, self.job = self.job, None
        try:
            unlocked, linked = job.result()
        except Exception as exc:
            self.status.setText(str(exc) or "Waiting for the keyboard to reconnect…")
            self.poll.start(1200)
            return
        if unlocked:
            self.heading.setText("Hatsu unlocked")
            self.instruction.setText("You can release both keys.")
            self.animation.set_unlocked(True)
            self.status.setText("Confirmed by the keyboard.")
            self.status.setStyleSheet("color:#9df8e6")
            self.cancel.hide()
            self.dismiss.start(900)
            return
        if linked is False:
            message = "Tap a key on each half to wake it, then try Dot + U."
        elif time.monotonic() - self.started > 12:
            message = "Still locked. Check the selected output and use your assigned Studio Unlock key if you remapped it."
        else:
            message = "Waiting for Dot + U on your Hatsu…"
        self.status.setText(message)
        self.poll.start(700 if self.bluetooth else 300)


def guide(parent, endpoint):
    dialog = UnlockDialog(parent, endpoint)
    try:
        return dialog.exec() == QDialog.DialogCode.Accepted
    finally:
        dialog.deleteLater()
