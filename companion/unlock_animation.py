"""Native unlock guide: hold the left Dot key, tap U, release both.

The key travel and the two-lane trace share one timeline, so what the trace shows
is exactly what the keys do. Success is drawn only after set_unlocked(True).
"""
from dataclasses import dataclass, replace
import math
import time

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QSizePolicy, QWidget

from board import COORDS, KEYS
import motion

DOT, U = 48, 7
STEPS = ("Hold Dot", "Tap U", "Release both")

# Guide timeline in seconds. Every step gets the same time, so the trace moves evenly.
LEAD, BEAT, PERIOD = .50, .70, 3.70
DOT_DOWN, U_DOWN, U_UP, DOT_UP = .55, 1.40, 1.90, 2.20
FINISH = LEAD + len(STEPS) * BEAT
SUCCESS = .75  # The dialog closes after about 0.9 s.

MINT, INK, PAPER = QColor("#9df8e6"), QColor("#0c221b"), QColor("#f0f3f5")
MUTED, LEGEND, LINE = QColor("#8f9e9f"), QColor("#6f7c7e"), QColor("#303738")
FACE_TOP, FACE_LOW = QColor("#232b2d"), QColor("#14191b")
WELL, TRACK = QColor("#020304"), QColor("#2b4742")
CENTER = QPointF(800, 185)  # Open space between the halves, in board units.
TRAVEL = 9


def ramp(t, start, length):
    """Smooth 0 to 1 step."""
    t = max(0.0, min(1.0, (t - start) / length))
    return t * t * (3 - 2 * t)


def settle(t, start, length):
    """Fast start and soft landing, for a key or a part reaching its stop."""
    t = max(0.0, min(1.0, (t - start) / length))
    return 1 - (1 - t) ** 3


def mix(a, b, t):
    return a + (b - a) * t


def fade(color, alpha):
    color = QColor(color)
    color.setAlphaF(max(0.0, min(1.0, alpha)))
    return color


@dataclass(frozen=True)
class Pose:
    dot: float = 0.0         # Key travel, 0 up and 1 down
    u: float = 0.0
    dot_focus: float = .45   # Rim emphasis on the two taught keys
    u_focus: float = .45
    sweep: float = 0.0       # Trace position in steps
    trace: float = 1.0       # Opacity of the drawn trace
    steps: tuple = (0.0, 0.0, 0.0)
    order: float = 0.0       # Number badges on the keys, for the still picture
    success: float = 0.0
    lock: float = 0.0
    wave: float = 1.0


STILL = Pose(dot=1, u=1, dot_focus=1, u_focus=1, sweep=3, steps=(1, 1, 1), order=1)
UNLOCKED = Pose(dot_focus=1, u_focus=1, sweep=3, success=1, lock=1)


def guide_pose(t):
    t %= PERIOD
    starts = [LEAD + i * BEAT for i in range(len(STEPS))] + [FINISH + .25]
    edges = [ramp(t, start - .06, .16) for start in starts]
    leave = ramp(t, FINISH + .30, .35)
    return Pose(
        dot=settle(t, DOT_DOWN, .15) - ramp(t, DOT_UP, .19),
        u=settle(t, U_DOWN, .12) - ramp(t, U_UP, .17),
        dot_focus=mix(.45, 1, ramp(t, LEAD - .25, .25) - leave),
        u_focus=mix(.45, 1, ramp(t, U_DOWN - .25, .25) - leave),
        sweep=max(0.0, min(3.0, (t - LEAD) / BEAT)),
        trace=1 - leave,
        steps=tuple(a - b for a, b in zip(edges, edges[1:])),
    )


def success_pose(t, start):
    """Continue from the pose on screen, so confirmation never makes a key jump."""
    up, fill = 1 - ramp(t, 0, .18), settle(t, 0, .32)
    return replace(
        UNLOCKED,
        dot=start.dot * up, u=start.u * up,
        dot_focus=mix(start.dot_focus, 1, fill), u_focus=mix(start.u_focus, 1, fill),
        sweep=mix(start.sweep, 3, fill), trace=mix(start.trace, 1, fill),
        steps=start.steps, order=start.order * up,
        success=ramp(t, .10, .26), lock=settle(t, .08, .34),
        wave=min(1.0, t / SUCCESS),
    )


class UnlockAnimation(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(420, 240)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setAccessibleName("Unlock key sequence")
        self._unlocked = False
        self._from = self._shown = Pose()
        self._start = time.monotonic()
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)
        self._describe()

    def sizeHint(self):
        return QSize(590, 320)

    def set_unlocked(self, unlocked):
        unlocked = bool(unlocked)
        if unlocked == self._unlocked:
            return
        self._from = self._pose()
        self._unlocked = unlocked
        self._describe()
        self._play()

    def _describe(self):
        self.setAccessibleDescription(
            "Keyboard unlocked." if self._unlocked else
            "Hold the left Dot key. Tap U while Dot stays held. Release both keys.")

    def _play(self):
        self._start = time.monotonic()
        if self.isVisible() and not motion.reduced():
            self._timer.start()
        else:
            self._timer.stop()
        self.update()

    def _tick(self):
        if motion.reduced() or self._unlocked and time.monotonic() - self._start >= SUCCESS:
            self._timer.stop()
        if self._pose() != self._shown:  # Nothing to repaint while the loop rests.
            self.update()

    def showEvent(self, event):
        super().showEvent(event)
        if self._unlocked:
            self.update()  # Confirmation is not replayed.
        else:
            self._play()

    def hideEvent(self, event):
        self._timer.stop()
        super().hideEvent(event)

    def _pose(self):
        if not self._timer.isActive():
            return UNLOCKED if self._unlocked else STILL
        elapsed = time.monotonic() - self._start
        return success_pose(elapsed, self._from) if self._unlocked else guide_pose(elapsed)

    # Drawing

    def paintEvent(self, event):
        pose = self._shown = self._pose()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        unit = max(.8, min(1.5, self.width() / 590, self.height() / 320))
        cue, edge = 78 * unit, 10 * unit
        room = self.height() - cue - 2 * edge
        scale = min((self.width() - 28) / 1602, room / 690)
        left = (self.width() - 1596 * scale) / 2
        top = edge + (room - 690 * scale) / 2
        p.save()
        p.translate(left, top + 12 * scale)
        p.scale(scale, scale)
        self._draw_board(p, pose)
        p.restore()
        self._draw_cue(p, pose, QRectF(left, self.height() - cue, 1596 * scale, cue), unit)
        p.end()

    def _font(self, pixels, weight=QFont.Weight.DemiBold):
        font = QFont(self.font())
        font.setPixelSize(max(1, round(pixels)))
        font.setWeight(weight)
        return font

    def _draw_board(self, p, pose):
        p.setPen(Qt.PenStyle.NoPen)
        for x, y in COORDS:
            p.setBrush(WELL)
            p.drawRoundedRect(QRectF(x - 3, y - 2, 102, 104), 12, 12)
        # Light sits on the plate, under the caps.
        for index, travel in ((DOT, pose.dot), (U, pose.u)):
            if travel > .01:
                x, y = COORDS[index]
                center = QPointF(x + 48, y + 52)
                glow = QRadialGradient(center, 112)
                glow.setColorAt(0, fade(MINT, .42 * travel))
                glow.setColorAt(.45, fade(MINT, .22 * travel))
                glow.setColorAt(1, fade(MINT, 0))
                p.setBrush(glow)
                p.drawEllipse(center, 112, 112)
        self._draw_bars(p, pose.success)
        self._draw_lock(p, pose)
        for index, (x, y) in enumerate(COORDS):
            sheen = 0.0
            if pose.wave < 1:
                distance = math.hypot(x + 48 - CENTER.x(), y + 48 - CENTER.y())
                offset = (distance - 1080 * pose.wave) / 130
                sheen = math.exp(-offset * offset) * (1 - pose.wave) ** .6
            if index == DOT:
                self._draw_key(p, x, y, KEYS[index], pose.dot, pose.dot_focus, sheen)
            elif index == U:
                self._draw_key(p, x, y, KEYS[index], pose.u, pose.u_focus, sheen)
            else:
                self._draw_key(p, x, y, KEYS[index], 0, 0, sheen)
        if pose.order > .01:
            for number, index in enumerate((DOT, U), 1):
                self._draw_badge(p, COORDS[index], number, pose.order)

    def _draw_key(self, p, x, y, label, travel, focus, sheen):
        drop = TRAVEL * travel
        face = QRectF(x + 3, y + 2 + drop, 90, 82)
        side = QLinearGradient(x, face.top(), x, y + 97)
        side.setColorAt(0, motion.lerp_color(QColor("#384346"), QColor("#7fd8c7"), travel))
        side.setColorAt(1, motion.lerp_color(QColor("#0f1416"), QColor("#2f5e55"), travel))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(side)
        p.drawRoundedRect(QRectF(x + 2, face.top() - 1, 92, y + 97 - face.top()), 10, 10)

        top = QLinearGradient(x, face.top(), x + 28, face.bottom())
        top.setColorAt(0, motion.lerp_color(FACE_TOP, QColor("#b3ffe9"), travel))
        top.setColorAt(1, motion.lerp_color(FACE_LOW, QColor("#86e6d2"), travel))
        p.setBrush(top)
        rim = max(focus, sheen)
        p.setPen(QPen(fade(MINT, .10 + .90 * rim), 2 + 2 * focus))
        p.drawRoundedRect(face, 8, 8)
        if sheen > .01:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(fade(MINT, .24 * sheen))
            p.drawRoundedRect(face, 8, 8)

        if focus:
            size = 52 if len(label) == 1 else 41
            # Cross quickly, so the legend never matches the brightness of its cap.
            ink = motion.lerp_color(MINT, INK, (travel - .35) / .15)
        else:
            size = 34 if len(label) == 1 else 26
            ink = motion.lerp_color(LEGEND, PAPER, .6 * sheen)
        p.setFont(self._font(size, QFont.Weight.DemiBold if focus else QFont.Weight.Medium))
        p.setPen(ink)
        p.drawText(face, Qt.AlignmentFlag.AlignCenter, label)

    def _draw_badge(self, p, corner, number, alpha):
        box = QRectF(corner[0] - 20, corner[1] - 20, 46, 46)
        p.setPen(QPen(fade(MINT, alpha), 3))
        p.setBrush(fade(WELL, alpha))
        p.drawRect(box)
        p.setFont(self._font(34))
        p.setPen(fade(PAPER, alpha))
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, str(number))

    def _draw_bars(self, p, light):
        for x in (625, 975):
            p.setPen(Qt.PenStyle.NoPen)
            if light > .01:
                glow = QRadialGradient(0, 0, 1)
                glow.setColorAt(0, fade(MINT, .26 * light))
                glow.setColorAt(1, fade(MINT, 0))
                p.save()
                p.translate(x, 182.5)
                p.scale(62, 158)
                p.setBrush(glow)
                p.drawEllipse(QPointF(), 1, 1)
                p.restore()
            p.setBrush(motion.lerp_color(QColor("#27302e"), MINT, light))
            p.drawRect(QRectF(x - 4, 85, 8, 195))

    def _draw_lock(self, p, pose):
        color = motion.lerp_color(QColor("#647072"), MINT, pose.success)
        p.save()
        p.translate(CENTER)
        shackle = QPainterPath(QPointF(-25, 2))
        shackle.lineTo(-25, -24)
        shackle.arcTo(QRectF(-25, -49, 50, 50), 180, -180)
        shackle.lineTo(25, 2)
        p.save()
        p.translate(25, 2 - 13 * pose.lock)
        p.rotate(24 * pose.lock)
        p.translate(-25, -2)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(color, 9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
        p.drawPath(shackle)
        p.restore()
        p.setPen(QPen(color, 5))
        p.setBrush(motion.lerp_color(QColor("#14191b"), MINT, pose.success))
        p.drawRoundedRect(QRectF(-42, 0, 84, 62), 7, 7)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(motion.lerp_color(color, INK, pose.success))
        p.drawRoundedRect(QRectF(-4.5, 19, 9, 24), 4.5, 4.5)
        p.restore()

    def _draw_cue(self, p, pose, area, unit):
        gutter = 38 * unit
        x0, width = area.left() + gutter, area.width() - gutter
        beat = width / len(STEPS)
        chip = 18 * unit
        text_font = self._font(13 * unit)
        for i, label in enumerate(STEPS):
            x = x0 + i * beat
            active = pose.steps[i]
            box = QRectF(round(x) + .5, round(area.top()) + 1.5, chip, chip)
            lit = max(active, pose.success)
            p.setPen(QPen(motion.lerp_color(QColor("#4b5759"), MINT, lit), 1))
            p.setBrush(motion.lerp_color(QColor("#0b0f10"), MINT, lit))
            p.drawRect(box)
            p.setFont(self._font(11.5 * unit))
            p.setPen(fade(motion.lerp_color(MUTED, INK, lit), 1 - 2 * pose.success))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, str(i + 1))
            if pose.success > .5:
                check = QPainterPath(box.topLeft() + QPointF(.26, .52) * chip)
                check.lineTo(box.topLeft() + QPointF(.43, .69) * chip)
                check.lineTo(box.topLeft() + QPointF(.75, .32) * chip)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(fade(INK, 2 * pose.success - 1), 1.8 * unit))
                p.drawPath(check)
            p.setFont(text_font)
            p.setPen(motion.lerp_color(MUTED, PAPER, lit))
            p.drawText(QRectF(box.right() + 8 * unit, box.top(), beat - chip - 12 * unit, chip),
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, label)

        def at(moment):
            return x0 + (moment - LEAD) / BEAT * beat

        bar = 6 * unit
        lanes = (("Dot", DOT_DOWN, DOT_UP, 37), ("U", U_DOWN, U_UP, 56))
        head = x0 + pose.sweep * beat
        for i in range(len(STEPS) + 1):
            x = round(x0 + i * width / len(STEPS))
            p.fillRect(QRectF(min(x, area.right() - 1), area.top() + 28 * unit, 1, 38 * unit), LINE)
        for name, down, up, y in lanes:
            y = round(area.top() + y * unit)
            p.setFont(self._font(12 * unit))
            p.setPen(MUTED)
            p.drawText(QRectF(area.left(), y - 9 * unit, gutter, 18 * unit),
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, name)
            p.fillRect(QRectF(x0, y, width, 1), LINE)
            press = QRectF(at(down), y - bar / 2 + .5, at(up) - at(down), bar)
            p.fillRect(press, TRACK)
            done = min(head, press.right()) - press.left()
            if done > 0:
                p.fillRect(QRectF(press.left(), press.top(), done, bar), fade(MINT, pose.trace))
        if 0 < pose.sweep < 3:
            shown = min(1.0, pose.sweep * 8, (3 - pose.sweep) * 8)
            p.fillRect(QRectF(head - .5, area.top() + 28 * unit, 1, 38 * unit), fade(PAPER, .8 * shown))
