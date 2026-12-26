"""Edit onboard Direct actions independently of Studio layer assignments."""
import json
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (QComboBox, QDialog, QFileDialog, QFrame, QGridLayout,
                               QHBoxLayout, QLineEdit, QMessageBox, QSpinBox,
                               QStackedWidget, QVBoxLayout)
import actions
import device
import unlock
from board import KEYS
from firmware_dialog import button, label
from motion import SegmentedBar


def spin(title, low, high):
    widget = QSpinBox()
    widget.setRange(low, high)
    widget.setSuffix(" ms")
    widget.setSingleStep(5)
    widget.setAccessibleName(title)
    widget.setFixedWidth(115)
    return widget


def position(title):
    field = QComboBox()
    field.setAccessibleName(title)
    field.addItem("Choose", -1)
    for i,name in enumerate(KEYS):
        if i not in (48,51):
            field.addItem(f"{i+1:02}   {name}", i)
    return field


def line(layout):
    row = QHBoxLayout()
    layout.addLayout(row)
    return row


class ActionsDialog(QDialog):
    def __init__(self,parent):
        super().__init__(parent)
        self.pool = parent.pool
        self.endpoint = self.previous = self.job = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.finish)
        self.setObjectName("window")
        self.setWindowTitle("Hatsu  /  Advanced actions")
        self.resize(920,560)
        root = QVBoxLayout(self)
        root.setContentsMargins(24,22,24,22)
        root.setSpacing(16)
        head = line(root)
        head.addWidget(label("Advanced actions","title"),1)
        head.addWidget(button("Import",self.load))
        head.addWidget(button("Export",self.export))
        head.addWidget(button("Read actions",self.read))
        self.stack = QStackedWidget()
        self.tabs = SegmentedBar(["Macros","Combos","Tap dance","Hold-tap"],self.stack.setCurrentIndex)
        root.addWidget(self.tabs)
        root.addWidget(self.stack,1)
        self.macros = self.sequence_page(False)
        self.combos = []
        grid = self.page("Press two physical keys together for one output. Numbers match the stock positions in Keymap.",
                         ["SLOT","FIRST","SECOND","LAYER","WINDOW","OUTPUT",""])
        for i in range(1,6):
            a,b = position(f"Combo {i} first"),position(f"Combo {i} second")
            layer = QComboBox()
            layer.addItems(["Base","Fn"])
            layer.setAccessibleName(f"Combo {i} layer")
            ms = spin(f"Combo {i} window",15,100)
            output = QLineEdit()
            output.setAccessibleName(f"Combo {i} output")
            output.setPlaceholderText("Esc")
            self.combos.append((a,b,layer,ms,output))
            for col,w in enumerate([label(f"C{i}","accent"),a,b,layer,ms,output,
                                    button("Clear",lambda checked=False,n=i-1:self.clear(n))]):
                grid.addWidget(w,i,col)
        grid.setColumnStretch(5,1)
        self.dances = self.sequence_page(True)
        grid = self.page("Choose how long to hold a dual-role key. These timers apply across all layers.",
                         ["BEHAVIOR","TAPPING TERM",""])
        self.mt = spin("Mod-Tap",75,600)
        self.lt = spin("Layer-Tap",75,600)
        for i,(name,field,desc) in enumerate([
                ("Mod-Tap",self.mt,"Hold for a modifier, tap for the key. A second press can trigger the hold early."),
                ("Layer-Tap",self.lt,"Hold for a layer, tap for the key. A shorter term brings the layer up sooner.")],1):
            grid.addWidget(label(name,"online"),i,0)
            grid.addWidget(field,i,1)
            grid.addWidget(label(desc),i,2)
        grid.setColumnStretch(2,1)
        grid.addWidget(button("Reset to 200 ms",self.reset_timing),3,0,1,2)
        grid.addWidget(label("Host pairing keeps its three-second hold."),3,2)
        foot = line(root)
        self.status = label("Read the current actions before editing. Wake both halves to save.")
        foot.addWidget(self.status,1)
        foot.addWidget(button("Close",self.reject))
        self.apply = button("Save actions",self.save,"action")
        self.apply.setEnabled(False)
        foot.addWidget(self.apply)
        self.fill(actions.blank())

    def reset_timing(self):
        self.mt.setValue(200)
        self.lt.setValue(200)

    def page(self,description,titles):
        frame = QFrame()
        frame.setObjectName("surface")
        self.stack.addWidget(frame)
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(20,18,20,18)
        layout.setSpacing(16)
        layout.addWidget(label(description))
        grid = QGridLayout()
        grid.setSpacing(12)
        layout.addLayout(grid)
        layout.addStretch()
        for i,title in enumerate(titles):
            grid.addWidget(label(title,"tag"),0,i)
        return grid

    def sequence_page(self,dance):
        kind = "Dance" if dance else "Macro"
        grid = self.page(
            ("Enter two or three outputs in tap order. The term is the time allowed between taps." if dance else
             "Enter up to 12 taps separated by spaces. Use + inside a shortcut. The gap follows each tap."),
            ["SLOT","SINGLE   /   DOUBLE   /   TRIPLE" if dance else "SEQUENCE","TERM" if dance else "GAP"])
        grid.setColumnStretch(1,1)
        fields = []
        for i in range(1,5):
            title = f"{kind} {i}"
            field = QLineEdit()
            field.setAccessibleName(title)
            field.setPlaceholderText(("Esc Tab Ctrl+Z" if dance else "Ctrl+C Alt+Tab Ctrl+V") if i==1 else "Unused")
            ms = spin(title+" timing",100,600) if dance else spin(title+" gap",5,250)
            grid.addWidget(label(title,"online"),i,0)
            grid.addWidget(field,i,1)
            grid.addWidget(ms,i,2)
            fields.append((field,ms))
        grid.addWidget(label(f"Assign Hatsu {kind} slots in Keymap after reading the updated keyboard. "
                             "Use Shift+A for uppercase, Space for a space, or Play for media."),5,0,1,3)
        return fields

    def clear(self,i):
        a,b,layer,ms,output = self.combos[i]
        for field in (a,b,layer):
            field.setCurrentIndex(0)
        ms.setValue(40)
        output.clear()

    def fill(self,p):
        self.mt.setValue(p["mt"])
        self.lt.setValue(p["lt"])
        for name,fields in (("macros",self.macros),("dances",self.dances)):
            for (field,ms),(text,value) in zip(fields,p[name]):
                field.setText(text)
                ms.setValue(value)
        for i,(x,y,l,t,key) in enumerate(p["combos"]):
            self.clear(i)
            if key:
                a,b,layer,ms,output = self.combos[i]
                a.setCurrentIndex(a.findData(x))
                b.setCurrentIndex(b.findData(y))
                layer.setCurrentIndex(l)
                ms.setValue(t)
                output.setText(key)
        self.clean = self.values()

    def values(self):
        p = actions.blank()
        p.update(mt=self.mt.value(),lt=self.lt.value())
        for name,fields in (("macros",self.macros),("dances",self.dances)):
            p[name] = [[field.text(),ms.value()] for field,ms in fields]
        for i,(a,b,layer,ms,out) in enumerate(self.combos):
            if a.currentIndex() or b.currentIndex() or out.text().strip():
                p["combos"][i] = [a.currentData(),b.currentData(),layer.currentIndex(),ms.value(),out.text().strip()]
        return p

    def discard(self):
        return self.clean == self.values() or QMessageBox.question(
            self,"Advanced actions","Discard the changes to this profile?",
            QMessageBox.Discard | QMessageBox.Cancel,QMessageBox.Cancel)==QMessageBox.Discard

    def reject(self):
        if not self.job and self.discard():
            super().reject()

    def load(self):
        path,_ = QFileDialog.getOpenFileName(self,"Import actions","","Actions (*.json)")
        if not path:
            return
        try:
            p = actions.decode(actions.encode(json.loads(Path(path).read_text("utf-8"))))
            if self.discard():
                self.fill(p)
                self.status.setText("Imported locally. Review all four tabs before saving.")
        except Exception as exc:
            self.status.setText(f"Cannot load profile. {exc}")

    def export(self):
        try:
            p = actions.decode(actions.encode(self.values()))
            path,_ = QFileDialog.getSaveFileName(self,"Export actions","hatsu-actions.json","Actions (*.json)")
            if path:
                Path(path).write_text(json.dumps(p,indent=2),"utf-8")
                self.clean = self.values()
                self.status.setText("Profile exported to this computer.")
        except Exception as exc:
            self.status.setText(str(exc))

    def read(self):
        if self.discard():
            self.run()

    def save(self):
        try:
            draft = actions.encode(self.values())
            if draft==self.previous:
                self.status.setText("No changes to save.")
                return
            old,new = actions.decode(self.previous),actions.decode(draft)
            changes = []
            for group,kind in (("macros","Macro"),("dances","Dance"),("combos","Combo")):
                for i,(before,after) in enumerate(zip(old[group],new[group]),1):
                    if before!=after:
                        changes.append(f"{kind} {i}")
            for name,title in (("mt","Mod-Tap"),("lt","Layer-Tap")):
                if old[name]!=new[name]:
                    changes.append(f"{title} {new[name]} ms")
            if QMessageBox.question(self,"Save actions to the connected controller?",
                "Replace these onboard settings?\n\n"+", ".join(changes)+
                "\n\nRelease all keys before saving. Key assignments stay unchanged.",
                QMessageBox.Save | QMessageBox.Cancel,QMessageBox.Cancel)==QMessageBox.Save:
                self.run(self.previous,draft)
        except Exception as exc:
            self.status.setText(str(exc))

    def run(self,*args,retry_path=None):
        self.saving = bool(args)
        self.retrying = retry_path is not None
        self.setEnabled(False)
        self.status.setText("Verifying onboard settings…")
        self.job = self.pool.submit(actions.exchange,*args,expected=self.endpoint if args else retry_path,with_path=True)
        self.timer.start(50)

    def finish(self):
        if not self.job.done():
            return
        self.timer.stop()
        job,self.job = self.job,None
        self.setEnabled(True)
        try:
            p,pending,self.endpoint = job.result()
            self.fill(p)
            self.previous = actions.encode(p)
            self.apply.setEnabled(True)
            self.status.setText("Older firmware. Tap left Dot + W to activate these settings." if pending else
                                "Saved and verified. Changes are active now." if self.saving else
                                "Read complete. These settings are active.")
        except device.UnlockRequired as exc:
            if self.retrying:
                self.status.setText("Still locked. Check your output and read again.")
            elif not unlock.guide(self, exc.endpoint):
                self.status.setText("Unlock canceled. Your draft is unchanged.")
            elif self.saving:
                self.status.setText("Unlocked. Review your actions and save again.")
            else:
                self.run(retry_path=exc.endpoint[2])
        except actions.ActionsBusy as exc:
            self.status.setText(str(exc))
        except Exception as exc:
            self.previous = None
            self.apply.setEnabled(False)
            self.status.setText(str(exc))
