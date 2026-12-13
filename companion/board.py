"""Interactive 52-position Hatsu, based on the firmware physical layout."""
from effects import level
import math
import time
from PySide6.QtCore import Qt, QTimer, Signal, QRectF
from PySide6.QtGui import QColor, QPainter, QFont, QLinearGradient, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget

KEYS = ("Esc Q W E R T Y U I O P \\ Tab A S D F G H J K L ; ' "
        "Fn Z X C V B N M , . / Fn Caps Fn⇅ [ ] Shift Space Enter Bksp Alt Ctrl Ctrl Alt Dot Del Win Dot").split()
FN = ("F1 F2 F3 F4 F5 F6 F7 F8 F9 F10 F11 F12 1 2 3 4 5 6 7 8 9 0 - = "
      "Fn Grave Prt Ins Home End PgUp PgDn Menu ↑ → Fn Caps Fn⇅ ← ↓ Shift Space Enter Bksp Alt Ctrl Ctrl Alt Dot Del Win Dot").split()
CONTROL = ("– Reset Restart Boot-L Tint Palette Speed Studio Boot-R Rst-R Power – BT1 BT2 BT3 Prev Play Next "
           "Fn Wave Off Test – – – USB BLE Word Vol− Vol+ Mute Ripple Rain Breath React – – – Dim Bright "
           "– – – – – – – – Dot – – Dot").split()
COORDS = [(x, y + row * 100) for row in range(3) for x, y in zip(
    (0,100,200,300,400,500,1000,1100,1200,1300,1400,1500), (65,40,15,0,26,42,42,26,0,15,40,65))]
COORDS += [(200,315),(300,315),(1200,315),(1300,315),(410,350),(515,370),(985,370),
           (1090,350),(410,565),(475,465),(1025,465),(1090,565),(530,570),(590,470),(910,470),(970,570)]
PALETTES = (("#38e894","#438cff","#30d4bc","#ef6288"),
            ("#ff803b","#ff3662","#ffba32","#a267ff"),
            ("#a7cee8","#21dbef","#9790ff","#82e47b"))
TINTS = ("#ff4740","#ff8926","#f6dc3a","#45e46a","#2bdfdd","#458aff","#ec55ff","#e4ebee")


def _out_cubic(t):
    t = max(0.0, min(1.0, t))
    u = 1.0 - t
    return 1.0 - u * u * u


class Board(QWidget):
    picked = Signal(str)

    def __init__(self):
        super().__init__()
        self.profile = (4 << 16, 0)
        self.labels = (KEYS, FN, CONTROL)
        self.slot = self.layer = 0
        self._prev_layer = 0
        self._layer_t = -10.0
        self.hover = -1
        self.strikes = {}
        self._presses = {}
        self._hover_glow = [0.0] * 52
        self._key_glow = [0.0] * 52
        self._accent_rgb = [56.0, 232.0, 148.0]  # Jade USB default
        self._bar_alpha = 1.0
        self.started = time.monotonic()
        self._last_paint = self.started
        self.setMouseTracking(True)
        self.setMinimumHeight(245)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update)
        self.timer.start(25)

    def set_layer(self, index):
        if index != self.layer:
            self._prev_layer = self.layer
            self.layer = index
            self._layer_t = time.monotonic()
            self.update()

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        self._last_paint = time.monotonic()
        if not self.timer.isActive():
            self.timer.start(25)

    def resizeEvent(self, event):
        self.scale = min((self.width()-36)/1600, (self.height()-24)/680)
        self.left = (self.width()-1600*self.scale)/2
        self.top = (self.height()-680*self.scale)/2

    def hit(self, point):
        x = (point.x()-self.left)/self.scale
        y = (point.y()-self.top)/self.scale
        return next((i for i,(a,b) in enumerate(COORDS) if a <= x < a+96 and b <= y < b+96), -1)

    def mouseMoveEvent(self, event):
        self.hover = self.hit(event.position())

    def leaveEvent(self, event):
        self.hover = -1

    def mousePressEvent(self, event):
        i = self.hit(event.position())
        if i >= 0:
            now = time.monotonic()
            self.strikes[i] = now
            self._presses[i] = now
            self.picked.emit("    /    ".join(f"{k}   {row[i]}" for k, row in zip(("Base","Fn","Dot"),self.labels)))

    def _draw_legend(self, p, rect, label, color, alpha=1.0, dy=0.0):
        if alpha <= 0.01:
            return
        f = QFont("Arial")
        f.setPixelSize(33 if len(label)==1 else 25 if len(label)<4 else 19 if len(label)<6 else 15)
        f.setWeight(QFont.Weight.DemiBold)
        p.setFont(f)
        c = QColor(color)
        c.setAlpha(round(c.alpha() * max(0.0, min(1.0, alpha))))
        p.setPen(c)
        p.drawText(rect.translated(0.0, dy), Qt.AlignmentFlag.AlignCenter, label)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(self.left, self.top)
        p.scale(self.scale, self.scale)

        now = time.monotonic()
        dt = min(0.05, max(0.001, now - self._last_paint))
        self._last_paint = now

        word = self.profile[0]
        mode = word >> 16 & 15
        tick = (0.04, 0.02, 0.06)[word >> 22 & 3]
        frame = int((now-self.started)/tick)
        ages = {j:int((now-start)/tick) for j,start in self.strikes.items()}
        tint = word >> (self.slot*4) & 15
        target_accent = QColor(TINTS[tint-1] if tint else PALETTES[word >> 24][self.slot])
        self.strikes = {k:v for k,v in self.strikes.items() if now-v < 3}
        self._presses = {k:v for k,v in self._presses.items() if now-v < 0.42}

        # Smooth accent RGB and Off-mode fade for the twin side bars
        bar_k = 1.0 - math.exp(-dt / 0.14)
        self._accent_rgb[0] += (target_accent.red() - self._accent_rgb[0]) * bar_k
        self._accent_rgb[1] += (target_accent.green() - self._accent_rgb[1]) * bar_k
        self._accent_rgb[2] += (target_accent.blue() - self._accent_rgb[2]) * bar_k
        target_alpha = 0.0 if mode == 5 else 1.0
        self._bar_alpha += (target_alpha - self._bar_alpha) * bar_k

        p.setPen(Qt.PenStyle.NoPen)
        # Subtle living vertical side-bar optical diffusion matching site/style.css .board::after
        if self._bar_alpha > 0.01:
            r, g, b = (round(c) for c in self._accent_rgb)
            breathe = 0.88 + 0.12 * math.sin(now * 1.5)  # calm ~4.2s optical cycle
            halo_a = round(50 * self._bar_alpha * breathe)
            core_a = round(198 * self._bar_alpha * (0.94 + 0.06 * math.sin(now * 1.5)))
            spec_a = round(125 * self._bar_alpha)
            for bx in (625, 975):
                bg = QRadialGradient(bx, 185, 165)
                bg.setColorAt(0, QColor(r, g, b, halo_a))
                bg.setColorAt(1, QColor(r, g, b, 0))
                p.setBrush(bg)
                p.drawEllipse(QRectF(bx - 68, 22, 136, 326))
                p.setBrush(QColor(r, g, b, core_a))
                p.drawRect(QRectF(bx - 4, 85, 8, 195))
                # Inner translucent acrylic highlight filament
                p.setBrush(QColor(235, 255, 250, spec_a))
                p.drawRect(QRectF(bx - 1, 92, 2, 181))

        for i,(x,y) in enumerate(COORDS):
            p.setBrush(QColor("#020304"))
            p.drawRoundedRect(QRectF(x-3,y-2,102,106),12,12)

        hover_k = 1.0 - math.exp(-dt / 0.07)
        glow_k = 1.0 - math.exp(-dt / 0.032)
        layer_progress = _out_cubic((now - self._layer_t) / 0.19) if self._layer_t > 0 else 1.0
        fn_active = self.layer == 1 or self.hover in (24, 35)

        for i,(x,y) in enumerate(COORDS):
            # Smooth hover trace
            target_h = 1.0 if i == self.hover else 0.0
            hg = self._hover_glow[i] + (target_h - self._hover_glow[i]) * hover_k
            self._hover_glow[i] = 0.0 if hg < 0.005 else hg

            # Physical keypress travel & optical click pulse
            travel = 0.0
            pulse = 0.0
            if i in self._presses:
                age = now - self._presses[i]
                if age < 0.045:
                    travel = 3.2 * (age / 0.045)
                elif age < 0.19:
                    travel = 3.2 * (1.0 - _out_cubic((age - 0.045) / 0.145))
                if age < 0.36:
                    u = 1.0 - (age / 0.36)
                    pulse = u * u

            raw = level(mode,i,frame,ages,fn_active)
            target_v = ((raw * (4-(word >> 20 & 3))+2)//4)/80
            v = self._key_glow[i] + (target_v - self._key_glow[i]) * glow_k
            self._key_glow[i] = 0.0 if v < 0.003 else v

            rect = QRectF(x + 3, y + 3 + travel, 90, 84)
            bevel = QLinearGradient(x, y + travel, x, y + 95)
            bevel.setColorAt(0, QColor("#384346"))
            bevel.setColorAt(1, QColor("#111618"))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(bevel)
            p.drawRoundedRect(rect.adjusted(-1, -1, 1, max(3.0, 8.0 - travel)), 9, 9)

            top = QLinearGradient(x, y + travel, x + 28, y + 85 + travel)
            top.setColorAt(0, QColor("#232b2d"))
            top.setColorAt(1, QColor("#14191b"))
            p.setBrush(top)
            rim_strength = max(hg, pulse)
            rim_alpha = round(26 + 229 * rim_strength)
            p.setPen(QPen(QColor(157, 248, 230, rim_alpha), 2.0 + 0.4 * pulse))
            p.drawRoundedRect(rect, 8, 8)

            # Backlight + subtle hover/click optical sheen
            combined_glow = min(1.0, v + 0.16 * hg + 0.34 * pulse)
            if combined_glow > 0.01:
                glow = QRadialGradient(rect.center(), 68)
                glow.setColorAt(0, QColor(185, 255, 242, round(154 * combined_glow)))
                glow.setColorAt(1, QColor(157, 248, 230, 0))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(glow)
                p.drawRoundedRect(rect, 8, 8)

            label = self.labels[self.layer][i]
            prev_label = self.labels[self._prev_layer][i]
            ink = QColor("#9df8e6") if i in (48, 51) else QColor("#ffffff") if (v > 0.25 or pulse > 0.25 or hg > 0.5) else QColor("#c6d1d2")

            if layer_progress < 0.995 and label != prev_label:
                self._draw_legend(p, rect, prev_label, ink, alpha=1.0 - layer_progress, dy=-3.5 * layer_progress)
                self._draw_legend(p, rect, label, ink, alpha=layer_progress, dy=3.5 * (1.0 - layer_progress))
            else:
                self._draw_legend(p, rect, label, ink)
        p.end()
