"""Restrained, hardware-inspired animations matching the Hatsu design language."""
from functools import lru_cache
from PySide6.QtCore import (
    QEasingCurve, QPoint, QPointF, QRectF, Qt, QTimer, QVariantAnimation,
)
from PySide6.QtGui import QGuiApplication, QColor, QFont, QLinearGradient, QPainter, QPen, QPolygon
from PySide6.QtWidgets import QButtonGroup, QGraphicsOpacityEffect, QFrame, QHBoxLayout, QPushButton, QStackedWidget, QWidget


def lerp_color(a, b, t):
    t = max(0.0, min(1.0, float(t)))
    return QColor(
        round(a.red() + (b.red() - a.red()) * t),
        round(a.green() + (b.green() - a.green()) * t),
        round(a.blue() + (b.blue() - a.blue()) * t),
        round(a.alpha() + (b.alpha() - a.alpha()) * t),
    )


@lru_cache(maxsize=1)
def _hints():
    # Keep the style hints alive while PySide accesses the child object.
    hints = QGuiApplication.styleHints()
    return hints, hints.accessibility()


def reduced():
    pref = _hints()[1].motionPreference()
    return pref == type(pref).ReducedMotion


def tween(widget, callback):
    anim = QVariantAnimation(widget)
    anim.setEasingCurve(QEasingCurve.Type.OutQuad)
    anim.valueChanged.connect(callback)
    return anim


def move(anim, start, end, duration):
    """Retarget from the currently displayed value, including during reversal."""
    anim.stop()
    anim.setDuration(duration)
    anim.setStartValue(float(start))
    anim.setEndValue(float(end))
    anim.start()
    if reduced() or not anim.parent().isVisible() or start == end:
        anim.setCurrentTime(duration)


class ActionButton(QPushButton):
    """Keep the label stationary and respond immediately to mouse or keyboard."""

    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self._hover = 0.0
        self._hover_anim = tween(self, self._set_hover)

    def _set_hover(self, value):
        self._hover = value
        self.update()

    def enterEvent(self, event):
        super().enterEvent(event)
        move(self._hover_anim, self._hover, 1, 95)

    def leaveEvent(self, event):
        super().leaveEvent(event)
        move(self._hover_anim, self._hover, 0, 125)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h, cut = self.width(), self.height(), 10
        poly = QPolygon([QPoint(0, 0), QPoint(w, 0), QPoint(w, h - cut), QPoint(w - cut, h), QPoint(0, h)])
        if not self.isEnabled():
            p.setBrush(QColor("#161c1e"))
            p.setPen(QPen(QColor("#2c3436"), 1))
            p.drawPolygon(poly)
            ink = QColor("#647072")
        else:
            base = lerp_color(QColor("#9df8e6"), QColor("#b3ffe9"), self._hover)
            fill = lerp_color(base, QColor("#74dec9"), float(self.isDown()))
            p.setBrush(fill)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawPolygon(poly)

            ink = QColor("#0c221b")

        p.setPen(ink)
        f = self.font()
        f.setWeight(f.Weight.DemiBold)
        p.setFont(f)
        p.drawText(self.rect().adjusted(10, 0, -10, 0), Qt.AlignmentFlag.AlignCenter, self.text())
        p.end()


class _SegmentHit(QPushButton):
    """Transparent interactive segment button for accessibility and QButtonGroup state."""

    def __init__(self, caption, parent=None):
        super().__init__(caption, parent)
        self.setObjectName("seg_hit")
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, event):
        # Painted cleanly by parent SegmentedBar for split-clip text inversion.
        pass

    def enterEvent(self, event):
        super().enterEvent(event)
        if self.parentWidget():
            self.parentWidget().update()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        if self.parentWidget():
            self.parentWidget().update()


class SegmentedBar(QFrame):
    """Architectural .layers segmented control with sliding plate & split-clip ink inversion."""

    def __init__(self, names, callback, parent=None):
        super().__init__(parent)
        self.setObjectName("tabbar")
        self._names = [n.upper() for n in names]
        self._buttons = []
        self._pos = 0.0
        self.group = QButtonGroup(self)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(1, 1, 1, 1)
        layout.setSpacing(0)
        for i, title in enumerate(self._names):
            b = _SegmentHit(title, self)
            self.group.addButton(b, i)
            layout.addWidget(b, 1)
            self._buttons.append(b)

        self._buttons[0].setChecked(True)
        self._anim = tween(self, self._on_slide)
        self.group.idToggled.connect(self._toggle)
        self.group.idClicked.connect(callback)

    def _toggle(self, index, checked):
        if checked:
            distance = abs(index - self._pos)
            move(self._anim, self._pos, index, round(90 + 35 * min(2, distance)))

    def _on_slide(self, value):
        self._pos = value
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        p.fillRect(0, 0, w, h, QColor("#070a0b"))

        n = len(self._buttons)
        inner_x, inner_y = 1.0, 1.0
        inner_w, inner_h = max(1.0, w - 2.0), max(1.0, h - 2.0)
        seg_w = inner_w / n

        # Subtle hover wash on inactive segments
        for i, btn in enumerate(self._buttons):
            if btn.underMouse() and not btn.isChecked():
                p.fillRect(QRectF(inner_x + i * seg_w, inner_y, seg_w, inner_h), QColor("#1b2325"))

        # Vertical hairline separators
        p.setPen(QPen(QColor("#424b4c"), 1))
        for i in range(1, n):
            x = round(inner_x + i * seg_w)
            p.drawLine(x, 1, x, h - 2)

        # Sliding #dce8e8 active plate
        plate_x = inner_x + self._pos * seg_w
        plate = QRectF(plate_x, inner_y, seg_w, inner_h)
        p.fillRect(plate, QColor("#dce8e8"))

        # Typography with split-clip inversion: light labels underneath, dark ink clipped to plate
        base_font = QFont(self._buttons[0].font())
        base_font.setPixelSize(12)
        base_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.0)
        base_font.setWeight(QFont.Weight.DemiBold)

        for i, title in enumerate(self._names):
            r = QRectF(inner_x + i * seg_w, inner_y, seg_w, inner_h)
            hovered = self._buttons[i].underMouse()
            p.setFont(base_font)
            p.setPen(QColor("#f0f3f5") if hovered else QColor("#aebabb"))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, title)

        p.save()
        p.setClipRect(plate)
        p.setFont(base_font)
        p.setPen(QColor("#0b1111"))
        for i, title in enumerate(self._names):
            r = QRectF(inner_x + i * seg_w, inner_y, seg_w, inner_h)
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, title)
        p.restore()

        # Crisp 1px architectural border matching #424b4c
        p.setPen(QPen(QColor("#424b4c"), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(0, 0, w - 1, h - 1)
        p.end()


class AnimatedStack(QStackedWidget):
    """Reveal the live page immediately, without sliding or snapshotting text."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._fade = QGraphicsOpacityEffect(self)
        self._fade.setEnabled(False)
        self.setGraphicsEffect(self._fade)
        self._anim = tween(self, self._fade.setOpacity)
        self._anim.finished.connect(lambda: self._fade.setEnabled(False))

    def setCurrentIndex(self, index):
        if index == self.currentIndex() or not 0 <= index < self.count():
            return
        self._anim.stop()
        self._fade.setEnabled(False)
        super().setCurrentIndex(index)
        if self.isVisible() and not reduced():
            self._fade.setOpacity(.84)
            self._fade.setEnabled(True)
            move(self._anim, .84, 1, 115)


class StatusBeacon(QWidget):
    """Static at rest. A small change of brightness indicates a scan."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(18, 18)
        self._state = "scanning"
        self._pulse = tween(self, lambda _: self.update())
        self._pulse.setEasingCurve(QEasingCurve.Type.InOutSine)
        self._pulse.setDuration(1500)
        self._pulse.setStartValue(.55)
        self._pulse.setKeyValueAt(.5, 1.0)
        self._pulse.setEndValue(.55)
        self._pulse.setLoopCount(-1)

    def set_state(self, state):
        if state != self._state:
            self._state = state
            self._sync()

    def _sync(self):
        if self.isVisible() and self._state == "scanning" and not reduced():
            self._pulse.start()
        else:
            self._pulse.stop()
        self.update()

    def hideEvent(self, event):
        self._pulse.stop()
        super().hideEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        self._sync()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        center = QPointF(self.width()/2, self.height()/2)
        p.setPen(Qt.PenStyle.NoPen)
        if self._state == "offline":
            p.setPen(QPen(QColor("#647072"), 1.4))
        else:
            if self._state == "scanning":
                p.setOpacity(self._pulse.currentValue())
            p.setBrush(QColor("#f5c26b" if self._state == "error" else "#9df8e6"))
        p.drawEllipse(center, 3.4, 3.4)
        p.end()


class ActivityRail(QWidget):
    """Keep brief requests quiet. Show a moving light only for longer work."""

    def __init__(self, steps=0, auto_run=False, parent=None):
        super().__init__(parent)
        self.setFixedHeight(2)
        self._steps = steps
        self._auto_run = auto_run
        self._step_pos = 0.0
        self._active = False
        self._alpha = 0.0
        self._target = 0
        self._step_anim = tween(self, self._on_step)
        self._fade = tween(self, self._opacity)
        self._fade.finished.connect(self._settle)
        self._delay = QTimer(self)
        self._delay.setSingleShot(True)
        self._delay.timeout.connect(self._begin)
        self._sweep = tween(self, lambda _: self.update())
        self._sweep.setEasingCurve(QEasingCurve.Type.Linear)
        self._sweep.setStartValue(0.0)
        self._sweep.setEndValue(1.0)
        self._sweep.setDuration(1650)
        self._sweep.setLoopCount(-1)

    def _on_step(self, value):
        self._step_pos = value
        self.update()

    def set_step(self, index):
        target = max(0, min(self._steps - 1, index))
        if self._steps and target != self._target:
            self._target = target
            move(self._step_anim, self._step_pos, target, 145)

    def _opacity(self, value):
        self._alpha = value
        self.update()

    def _settle(self):
        if not self._active:
            self._sweep.stop()

    def _begin(self):
        if self._active and self.isVisible():
            if not reduced():
                self._sweep.start()
            move(self._fade, self._alpha, 1, 110)

    def set_active(self, active):
        if self._active == active:
            return
        self._active = active
        self._delay.stop()
        if active:
            if self._alpha:
                self._begin()
            elif self.isVisible():
                self._delay.start(220)
        else:
            self._fade.stop()
            if self._alpha:
                move(self._fade, self._alpha, 0, 100)
            else:
                self._settle()

    def showEvent(self, event):
        super().showEvent(event)
        if self._auto_run:
            self.set_active(True)
        elif self._active:
            self._delay.start(220)

    def hideEvent(self, event):
        self._delay.stop()
        self._sweep.stop()
        self._fade.stop()
        self._step_anim.stop()
        self._step_pos = self._target
        if self._auto_run:
            self._active = False
        self._alpha = 0.0
        super().hideEvent(event)

    def paintEvent(self, event):
        w, h = self.width(), self.height()
        if not self._steps and not self._alpha:
            return
        p = QPainter(self)
        if self._steps:
            p.fillRect(self.rect(), QColor("#27302e"))
            width = w / self._steps
            p.fillRect(QRectF(self._step_pos * width, 0, width, h), QColor("#9df8e6"))
        else:
            p.setOpacity(self._alpha)
            p.fillRect(self.rect(), QColor("#27302e"))
            span = w * .38
            x = (w + span) * self._sweep.currentValue() - span
            if reduced():
                x = (w - span) / 2
            grad = QLinearGradient(x, 0, x + span, 0)
            grad.setColorAt(0, QColor("#27302e"))
            grad.setColorAt(.5, QColor("#80d9c8"))
            grad.setColorAt(1, QColor("#27302e"))
            p.fillRect(QRectF(x, 0, span, h), grad)
        p.end()
