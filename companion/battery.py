"""Read-only battery diagnostics. Numeric gaps are never replaced by zero."""
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import struct
import time

from PySide6.QtCore import QEasingCurve, QStandardPaths, Qt, QPointF, QVariantAnimation
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
                               QComboBox, QFrame, QWidget, QFileDialog, QMessageBox)

PHASES = ("Not charging", "Pre-charge", "Fast charge", "Terminated")
ERRORS = ((1,"Voltage I²C"), (2,"Charge I²C"), (4,"Charger I²C"),
          (8,"Charger ID"), (16,"Voltage range"), (32,"Charge range"))
COLUMNS = ("charge_pct","voltage_v","vcell_raw","soc_raw","charger","reg08","status")
COLORS = ("#9df8e6","#78c7e8")


def missing(status, percent=None):
    return (percent,None,None,None,None,None,status)


def decode_sample(raw):
    voltage, soc, register, flags = struct.unpack(">HHBB",raw)
    if flags & 128:
        return missing("Stale sample")
    if not flags & 64:
        return missing("Waiting for sample")
    if voltage > 16383 and not flags & 1:
        flags |= 16
    if soc > 100*256 and not flags & 2:
        flags |= 32
    errors = [msg for bit,msg in ERRORS if flags & bit]
    phase = PHASES[(register >> 3) & 3]
    if not register & 4:
        phase += " · no power good"
    return (None if flags & 34 else round(soc/256, 3),
            None if flags & 17 else round(voltage * 0.000305, 6),
            None if flags & 1 else voltage, None if flags & 2 else soc,
            None if flags & 12 else phase, None if flags & 12 else register,
            ", ".join(errors) or "Read OK")


def readings(state):
    pair = []
    for i, side in enumerate(("left","right")):
        if not state:
            sample = missing("USB unavailable")
        elif i and not state["split"]:
            sample = missing("Split offline")
        elif state.get("report_error"):
            sample = missing("USB report error")
        elif "samples" in state:
            sample = decode_sample(state["samples"][i])
        elif state.get("diagnostics"):
            sample = missing("Waiting for sample")
        elif i and state[side] == 0:
            sample = missing("0% unconfirmed")
        elif state[side] <= 100:
            sample = missing("Last split report" if i else "Last gauge report",state[side])
        else:
            sample = missing("Unavailable")
        pair.append(sample)
    return pair


class History:
    def __init__(self,path):
        self.path = path
        self.rows = []
        if path.exists():
            with path.open(encoding="utf8") as f:
                for line in f:
                    try:
                        row = json.loads(line)
                        if (len(row)==3 and type(row[0]) in (int,float)
                                and all(len(s)==7 and all(v is None or type(v) in (int,float)
                                        for v in s[:4]) for s in row[1:])):
                            self.rows.append(row)
                    except (ValueError,TypeError,KeyError,IndexError):
                        continue
        self.rows = self.rows[-2880:]

    def record(self,now,pair):
        if self.rows and 0 <= now-self.rows[-1][0] < 30:
            if all(tuple(a)==tuple(b) for a,b in zip(pair,self.rows[-1][1:])):
                return
            if now-self.rows[-1][0]<10 and all(a[-1]==b[-1] for a,b in zip(pair,self.rows[-1][1:])):
                return
        self.path.parent.mkdir(parents=True,exist_ok=True)
        row = [now,*pair]
        with self.path.open("a",encoding="utf8") as f:
            f.write(json.dumps(row)+"\n")
        self.rows.append(row)
        if len(self.rows)>2880:
            self.rows=self.rows[-2400:]
            tmp=self.path.with_suffix(".tmp")
            tmp.write_text("".join(json.dumps(r)+"\n" for r in self.rows),encoding="utf8")
            tmp.replace(self.path)

    def export(self,path):
        with open(path,"w",newline="",encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(["time_local"]+[side+"_"+key for side in ("left","right") for key in COLUMNS])
            for stamp,left,right in self.rows:
                writer.writerow([datetime.fromtimestamp(stamp,timezone.utc).astimezone().isoformat(),*left,*right])


class Trend(QWidget):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.measure = 0
        self._reveal = 1.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(210)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_reveal)
        self.setMinimumHeight(165)

    def _on_reveal(self, value):
        self._reveal = float(value)
        self.update()

    def animate_switch(self):
        if not self.isVisible():
            self._reveal = 1.0
            self.update()
            return
        self._anim.stop()
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.start()

    def paintEvent(self,event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        end = time.time()
        start = max(end-86400,min(end-300,self.rows[0][0])) if self.rows else end-300
        series = [[(r[0],r[i][self.measure]) for r in self.rows if r[0]>=start] for i in (1,2)]
        values = [v for data in series for _,v in data if v is not None]
        p.fillRect(self.rect(), QColor("#070a0b"))
        p.setPen(QPen(QColor("#303738"), 1))
        p.drawRect(self.rect().adjusted(0, 0, -1, -1))
        p.setPen(QColor("#8f9e9f"))
        if not values:
            p.drawText(self.rect(),Qt.AlignmentFlag.AlignCenter,"No voltage readings yet" if self.measure else "Waiting for a confirmed charge reading")
            p.end()
            return
        low,high = (min(values)-0.03,max(values)+0.03) if self.measure else (0,100)
        width,height = self.width()-92,self.height()-46
        for i in range(5):
            y = round(12+height*i/4)
            p.setPen(QColor("#242c2e"))
            p.drawLine(68,y,68+width,y)
            v = high-(high-low)*i/4
            p.setPen(QColor("#8f9e9f"))
            p.drawText(8,y+5,f"{v:.3f} V" if self.measure else f"{v:.0f}%")
        for i in range(5):
            stamp = start+(end-start)*i/4
            p.drawText(round(46+width*i/4),height+38,datetime.fromtimestamp(stamp).strftime("%H:%M"))
        for data,color in zip(series,COLORS):
            last = None
            base_y = 12 + height
            col = QColor(color)
            col.setAlpha(round(255 * self._reveal))
            p.setPen(QPen(col, 2))
            for stamp,v in data:
                if v is None:
                    last = None
                    continue
                target_y = 12 + height * (high - v) / (high - low)
                y = base_y + (target_y - base_y) * (0.72 + 0.28 * self._reveal)
                pt = QPointF(68 + width * (stamp - start) / (end - start), y)
                if last and stamp-last[0]<65:
                    p.drawLine(last[1],pt)
                else:
                    p.drawEllipse(pt,2,2)
                last = stamp,pt
            if last:
                halo = QColor(color)
                halo.setAlpha(round(62 * self._reveal))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(halo)
                p.drawEllipse(last[1], 7, 7)
                p.setBrush(col)
                p.drawEllipse(last[1], 3, 3)
                p.setBrush(Qt.BrushStyle.NoBrush)
        p.end()


def label(value,style=""):
    w = QLabel(value)
    w.setObjectName(style)
    return w


class BatteryWindow(QDialog):
    def __init__(self,parent,combo_type=QComboBox):
        super().__init__(parent)
        self.setObjectName("window")
        self.setWindowTitle("Hatsu  /  Battery diagnostics")
        self.resize(880,650)
        self.history = None
        root = QVBoxLayout(self)
        root.setContentsMargins(24,22,24,22)
        root.setSpacing(14)
        head = QHBoxLayout()
        root.addLayout(head)
        head.addWidget(label("Battery diagnostics","title"))
        head.addStretch()
        self.updated = label("Waiting for USB","small")
        head.addWidget(self.updated)
        cards = QHBoxLayout()
        root.addLayout(cards)
        self.cells = []
        for name,color in zip(("LEFT","RIGHT"),COLORS):
            frame = QFrame()
            frame.setObjectName("panel")
            cards.addWidget(frame,1)
            section = QVBoxLayout(frame)
            section.setContentsMargins(18,14,18,14)
            section.setSpacing(8)
            title = label("●   "+name,"tag")
            title.setStyleSheet("color:"+color)
            section.addWidget(title)
            cell = []
            for field in ("Charge","Cell voltage","Raw VCELL / SOC","Charger","Reading"):
                line = QHBoxLayout()
                section.addLayout(line)
                line.addWidget(label(field,"small"))
                line.addStretch()
                val = label("—","title" if not cell else "")
                line.addWidget(val)
                cell.append(val)
            self.cells.append(cell)
        self.detail = label("","small")
        self.detail.setWordWrap(True)
        self.detail.setMinimumHeight(38)
        root.addWidget(self.detail)
        toolbar = QHBoxLayout()
        root.addLayout(toolbar)
        toolbar.addWidget(label("HISTORY   /   LOCAL TIME","tag"))
        toolbar.addStretch()
        self.measure = combo_type()
        self.measure.addItems(["Charge (%)","Voltage (V)"])
        toolbar.addWidget(self.measure)
        self.trend = Trend()
        self.measure.currentIndexChanged.connect(self.change_chart)
        root.addWidget(self.trend,1)
        footer = QHBoxLayout()
        root.addLayout(footer)
        self.count = label("History records while this window is open.","small")
        footer.addWidget(self.count)
        footer.addStretch()
        self.csv = QPushButton("Export CSV")
        self.csv.clicked.connect(self.export)
        self.csv.setEnabled(False)
        footer.addWidget(self.csv)
        done = QPushButton("Close")
        done.clicked.connect(self.close)
        footer.addWidget(done)
        self.display(None)

    def change_chart(self,index):
        self.trend.measure = index
        self.trend.animate_switch()

    def display(self,state):
        now = time.time()
        pair = readings(state)
        for cells,sample in zip(self.cells,pair):
            pct,v,raw,soc,phase,reg,status = sample
            nums = " / ".join("—" if n is None else f"0x{n:04X}" for n in (raw,soc))
            values = ("—" if pct is None else f"{pct:g}%", "—" if v is None else f"{v:.3f} V",
                      nums,phase or "—",status)
            for cell,value in zip(cells,values):
                cell.setText(value)
            cells[4].setStyleSheet("color:#9df8e6" if status=="Read OK" else "color:#f5c26b")
        self.updated.setText("USB check   "+datetime.now().strftime("%H:%M:%S") if state else "USB unavailable")
        if not state:
            msg = "Connect Hatsu Left over USB. History gaps are left blank."
        elif not state.get("diagnostics"):
            msg = ("Current firmware sends cached percentages only. A right-side zero can also mean a dropped link. "
                   "Voltage, raw registers and charger phase require the diagnostics firmware.")
        else:
            msg = ("Read-only samples. Allow up to 12 seconds for both gauges. A missing right reading can mean "
                   "the right half is offline or running older firmware. Voltage is measured at the gauge.")
        self.detail.setText(msg)
        try:
            if state and state.get("source"):
                path = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation))/"battery"/(state["source"]+".jsonl")
                if not self.history or self.history.path != path:
                    self.history = History(path)
            if self.history:
                self.history.record(now,pair)
                self.trend.rows = self.history.rows
                self.trend.update()
                self.count.setText(f"{len(self.history.rows)} samples   /   Saved locally while open   /   Last 24 h shown")
                self.csv.setEnabled(True)
        except OSError as e:
            self.count.setText("Could not save local history.")
            self.count.setToolTip(str(e))

    def export(self):
        file,_ = QFileDialog.getSaveFileName(self,"Export readings","Hatsu-battery.csv","CSV (*.csv)")
        if file:
            try:
                self.history.export(file)
            except OSError as e:
                QMessageBox.warning(self,"Export",str(e))
