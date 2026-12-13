"""Restrained, hardware-inspired animations matching the Hatsu design language."""
import math
import time
from PySide6.QtCore import (
    QEasingCurve, QPoint, QPointF, QRectF, Qt, QTimer, QVariantAnimation,
)
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen, QPolygon, QRadialGradient
from PySide6.QtWidgets import QButtonGroup, QFrame, QHBoxLayout, QPushButton, QStackedWidget, QWidget


def lerp_color(a, b, t):
    t = max(0.0, min(1.0, float(t)))
    return QColor(
        round(a.red() + (b.red() - a.red()) * t),
        round(a.green() + (b.green() - a.green()) * t),
        round(a.blue() + (b.blue() - a.blue()) * t),
        round(a.alpha() + (b.alpha() - a.alpha()) * t),
    )


class ActionButton(QPushButton):
    """Chamfered mint primary CTA with smooth hover/press ink and subtle optical sheen."""

    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self._hover = 0.0
        self._press = 0.0
        self._sheen = -1.0

        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(150)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hover_anim.valueChanged.connect(self._set_hover)

        self._press_anim = QVariantAnimation(self)
        self._press_anim.setDuration(90)
        self._press_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._press_anim.valueChanged.connect(self._set_press)

        self._sheen_anim = QVariantAnimation(self)
        self._sheen_anim.setDuration(360)
        self._sheen_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._sheen_anim.valueChanged.connect(self._set_sheen)
        self._sheen_anim.finished.connect(self._clear_sheen)

    def _set_hover(self, v):
        self._hover = float(v)
        self.update()

    def _set_press(self, v):
        self._press = float(v)
        self.update()

    def _set_sheen(self, v):
        self._sheen = float(v)
        self.update()

    def _clear_sheen(self):
        self._sheen = -1.0
        self.update()

    def enterEvent(self, event):
        super().enterEvent(event)
        if self.isEnabled():
            self._hover_anim.stop()
            self._hover_anim.setStartValue(self._hover)
            self._hover_anim.setEndValue(1.0)
            self._hover_anim.start()
            self._sheen_anim.stop()
            self._sheen_anim.setStartValue(-0.25)
            self._sheen_anim.setEndValue(1.25)
            self._sheen_anim.start()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover)
        self._hover_anim.setEndValue(0.0)
        self._hover_anim.start()

    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        if self.isEnabled() and event.button() == Qt.MouseButton.LeftButton:
            self._press_anim.stop()
            self._press_anim.setStartValue(self._press)
            self._press_anim.setEndValue(1.0)
            self._press_anim.start()

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        self._press_anim.stop()
        self._press_anim.setStartValue(self._press)
        self._press_anim.setEndValue(0.0)
        self._press_anim.start()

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
            fill = lerp_color(base, QColor("#74dec9"), self._press)
            p.setBrush(fill)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawPolygon(poly)

            # Restrained diagonal optical sheen sweep across the chamfered face on hover
            if 0.0 <= self._sheen <= 1.25:
                from PySide6.QtGui import QPainterPath
                clip = QPainterPath()
                clip.addPolygon(poly)
                p.save()
                p.setClipPath(clip)
                cx = w * self._sheen
                grad = QLinearGradient(cx - 42, 0, cx + 42, h)
                grad.setColorAt(0.0, QColor(255, 255, 255, 0))
                grad.setColorAt(0.5, QColor(255, 255, 255, 62))
                grad.setColorAt(1.0, QColor(255, 255, 255, 0))
                p.fillRect(self.rect(), grad)
                p.restore()
            ink = QColor("#0c221b")

        p.setPen(ink)
        f = self.font()
        f.setWeight(f.Weight.DemiBold)
        p.setFont(f)
        dy = round(self._press)
        p.drawText(self.rect().adjusted(10, dy, -10, dy), Qt.AlignmentFlag.AlignCenter, self.text())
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
        self._glint = 0.0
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
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(190)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_slide)
        self._anim.finished.connect(self._on_done)

        self.group.idClicked.connect(self._slide_to)
        self.group.idClicked.connect(callback)

    def _slide_to(self, index):
        if not self.isVisible() or self.width() <= 0:
            self._pos = float(index)
            self._glint = 0.0
            self.update()
            return
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(float(index))
        self._anim.start()

    def _on_slide(self, value):
        self._pos = float(value)
        frac = abs(self._pos - round(self._pos))
        self._glint = min(1.0, frac * 2.4)
        self.update()

    def _on_done(self):
        self._glint = 0.0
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

        # Subtle 2px Hatsu mint optical glint along the bottom edge while gliding
        if self._glint > 0.02:
            p.fillRect(
                QRectF(plate_x, inner_y + inner_h - 2.0, seg_w, 2.0),
                QColor(157, 248, 230, int(210 * self._glint)),
            )

        # Typography with split-clip inversion: light labels underneath, dark ink clipped to plate
        base_font = QFont("Consolas")
        base_font.setPixelSize(12)
        base_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.0)
        bold_font = QFont(base_font)
        bold_font.setWeight(QFont.Weight.Bold)

        for i, title in enumerate(self._names):
            r = QRectF(inner_x + i * seg_w, inner_y, seg_w, inner_h)
            hovered = self._buttons[i].underMouse()
            p.setFont(base_font)
            p.setPen(QColor("#f0f3f5") if hovered else QColor("#aebabb"))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, title)

        p.save()
        p.setClipRect(plate)
        p.setFont(bold_font)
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


class _StackOverlay(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.old_pix = None
        self.new_pix = None
        self.progress = 1.0
        self.direction = 1
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#0b0f10"))
        t = self.progress
        shift = 8.0
        out_alpha = max(0.0, 1.0 - t * 1.75)
        in_alpha = max(0.0, min(1.0, (t - 0.14) / 0.86))
        if self.old_pix is not None and out_alpha > 0.01:
            p.setOpacity(out_alpha)
            p.drawPixmap(QPointF(-shift * self.direction * t, 0.0), self.old_pix)
        if self.new_pix is not None and in_alpha > 0.01:
            p.setOpacity(in_alpha)
            p.drawPixmap(QPointF(shift * self.direction * (1.0 - t), 0.0), self.new_pix)
        p.end()


class AnimatedStack(QStackedWidget):
    """QStackedWidget with crisp 180ms cross-fade + directional micro-settle."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._overlay = _StackOverlay(self)
        self._overlay.hide()
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(185)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._step)
        self._anim.finished.connect(self._finish)

    def _step(self, value):
        self._overlay.progress = float(value)
        self._overlay.update()

    def _finish(self):
        self._overlay.hide()
        self._overlay.old_pix = None
        self._overlay.new_pix = None

    def setCurrentIndex(self, index):
        old_idx = self.currentIndex()
        if index == old_idx or old_idx < 0 or not self.isVisible() or self.width() <= 0:
            self._anim.stop()
            self._finish()
            super().setCurrentIndex(index)
            return

        # Capture outgoing visual frame (if already mid-transition, capture overlay itself)
        old_pix = self._overlay.grab() if self._overlay.isVisible() else self.currentWidget().grab()
        self._anim.stop()
        super().setCurrentIndex(index)
        cur = self.currentWidget()
        if cur is not None:
            cur.resize(self.size())
            new_pix = cur.grab()
        else:
            new_pix = None

        self._overlay.old_pix = old_pix
        self._overlay.new_pix = new_pix
        self._overlay.direction = 1 if index > old_idx else -1
        self._overlay.progress = 0.0
        self._overlay.setGeometry(self.rect())
        self._overlay.show()
        self._overlay.raise_()
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.start()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._overlay.isVisible():
            self._overlay.setGeometry(self.rect())


class StatusBeacon(QWidget):
    """7px mint telemetry beacon matching site/style.css .scene span::before."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(18, 18)
        self._state = "scanning"
        self._started = time.monotonic()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.update)
        self._timer.start(45)

    def set_state(self, state):
        if state == self._state:
            return
        self._state = state
        if state in ("connected", "scanning"):
            if not self._timer.isActive():
                self._timer.start(45)
        else:
            self._timer.stop()
        self.update()

    def hideEvent(self, event):
        self._timer.stop()
        super().hideEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        if self._state in ("connected", "scanning") and not self._timer.isActive():
            self._timer.start(45)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy = self.width() / 2.0, self.height() / 2.0
        now = time.monotonic() - self._started

        if self._state == "connected":
            pulse = 0.5 + 0.5 * math.sin(now * 2.0)  # calm 3.1s breathe
            halo = QRadialGradient(cx, cy, 8.5)
            halo.setColorAt(0.0, QColor(136, 255, 222, int(85 + 65 * pulse)))
            halo.setColorAt(1.0, QColor(136, 255, 222, 0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(halo)
            p.drawEllipse(QPointF(cx, cy), 8.5, 8.5)
            p.setBrush(QColor("#9df8e6"))
            p.drawEllipse(QPointF(cx, cy), 3.4, 3.4)
        elif self._state == "scanning":
            pulse = 0.5 + 0.5 * math.sin(now * 5.2)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(157, 248, 230, int(90 + 145 * pulse)), 1.6))
            p.drawEllipse(QPointF(cx, cy), 3.6 + 1.4 * pulse, 3.6 + 1.4 * pulse)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(157, 248, 230, int(120 + 115 * pulse)))
            p.drawEllipse(QPointF(cx, cy), 2.1, 2.1)
        elif self._state == "error":
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#f5c26b"))
            p.drawEllipse(QPointF(cx, cy), 3.2, 3.2)
        else:
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor("#647072"), 1.5))
            p.drawEllipse(QPointF(cx, cy), 3.4, 3.4)
        p.end()


class ActivityRail(QWidget):
    """2px Hatsu .rail bar: supports sliding step progress or optical activity sweep."""

    def __init__(self, steps=0, auto_run=False, parent=None):
        super().__init__(parent)
        self.setFixedHeight(2)
        self._steps = steps
        self._auto_run = auto_run
        self._step_pos = 0.0
        self._active = False
        self._alpha = 0.0
        self._phase = 0.0
        self._last = time.monotonic()

        self._step_anim = QVariantAnimation(self)
        self._step_anim.setDuration(220)
        self._step_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._step_anim.valueChanged.connect(self._on_step)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)

    def _on_step(self, value):
        self._step_pos = float(value)
        self.update()

    def set_step(self, index):
        if self._steps <= 0:
            return
        target = max(0.0, min(float(self._steps - 1), float(index)))
        if not self.isVisible() or self.width() <= 0:
            self._step_pos = target
            self.update()
            return
        self._step_anim.stop()
        self._step_anim.setStartValue(self._step_pos)
        self._step_anim.setEndValue(target)
        self._step_anim.start()

    def set_active(self, active):
        active = bool(active)
        if active == self._active:
            return
        self._active = active
        self._last = time.monotonic()
        if active and not self._timer.isActive():
            self._phase = 0.0
            self._timer.start(22)
        elif not active and self._alpha > 0.01 and not self._timer.isActive():
            self._timer.start(22)

    def showEvent(self, event):
        super().showEvent(event)
        if self._steps == 0 and self._auto_run and not self._active:
            self.set_active(True)

    def hideEvent(self, event):
        self._timer.stop()
        self._active = False
        self._alpha = 0.0
        super().hideEvent(event)

    def _tick(self):
        now = time.monotonic()
        dt = min(0.05, max(0.001, now - self._last))
        self._last = now
        target = 1.0 if self._active else 0.0
        rate = 7.5 if self._active else 5.0
        self._alpha += (target - self._alpha) * min(1.0, dt * rate)
        self._phase = (self._phase + dt * 0.92) % 1.0
        if not self._active and self._alpha < 0.015:
            self._alpha = 0.0
            self._timer.stop()
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        w, h = self.width(), self.height()
        if self._steps > 0:
            p.fillRect(0, 0, w, h, QColor("#27302e"))
            seg_w = w / float(self._steps)
            x = self._step_pos * seg_w
            p.fillRect(QRectF(x, 0, seg_w, h), QColor("#9df8e6"))
        else:
            if self._alpha <= 0.01:
                p.end()
                return
            p.fillRect(0, 0, w, h, QColor(39, 48, 46, int(235 * self._alpha)))
            span = max(72.0, w * 0.24)
            cx = -span * 0.5 + (w + span) * self._phase
            grad = QLinearGradient(cx - span * 0.5, 0, cx + span * 0.5, 0)
            a = int(255 * self._alpha)
            grad.setColorAt(0.0, QColor(157, 248, 230, 0))
            grad.setColorAt(0.42, QColor(157, 248, 230, int(a * 0.65)))
            grad.setColorAt(0.65, QColor(180, 255, 240, a))
            grad.setColorAt(1.0, QColor(157, 248, 230, 0))
            p.fillRect(QRectF(0, 0, w, h), grad)
        p.end()
