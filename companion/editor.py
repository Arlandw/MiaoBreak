"""Visual Studio keymap editor. All edits are local until explicit confirmation."""
from copy import deepcopy
import json
from pathlib import Path

from PySide6.QtCore import Qt, QStandardPaths, QTimer
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QVBoxLayout, QComboBox, QLineEdit,
                               QListWidget, QMessageBox, QFileDialog, QFrame)
from board import Board, KEYS
from action_editor import ActionsDialog
from firmware_dialog import label, button
from motion import SegmentedBar, ActionButton
import device
import unlock
import keymap
from layout import legends, label as legend


TYPING_HELP = {
    "Sticky Key": "Tap once, then press the next key within one second. You can stack modifiers.",
    "Key Toggle": "Tap once to hold the modifier. Tap again to release it before changing layouts.",
    "Key Repeat": "Repeat the last keyboard key with its modifiers. Media keys are ignored.",
    "Caps Word": "Capitalize the next word. Space ends Caps Word.",
    "Grave/Escape": "Tap for Escape. Hold Shift or GUI and tap for a grave accent.",
    "Sticky Layer": "Tap to use this layer for the next key within one second.",
}


def row(layout):
    line = QHBoxLayout()
    layout.addLayout(line)
    return line


def backup_folder():
    return Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)) / "layout-backups"


def save(snapshot, draft):
    name, port, _ = device.controller()
    if not port or name != snapshot["controller"]:
        raise ValueError("Reconnect the original keyboard.")
    return device.apply_layout(port, snapshot, draft, lambda s:keymap.backup(backup_folder(), s))


class Editor(QDialog):
    def __init__(self, parent, selected=0, layer=0):
        super().__init__(parent)
        self.setObjectName("window")
        self.setWindowTitle("Hatsu  /  Keymap")
        self.resize(1120, 680)
        self.setMinimumSize(980, 610)
        self.pool = parent.pool
        self.job = self.confirmed = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.finish)
        self.history, self.future = [], []
        self.index, self.pos = layer, selected
        root = QVBoxLayout(self)
        root.setContentsMargins(22,20,22,20)
        root.setSpacing(15)
        top = row(root)
        top.addWidget(label("Keymap", "title"))
        top.addSpacing(14)
        self.source = label("", "accent")
        top.addWidget(self.source, 1)
        top.addWidget(button("Backups", self.backups))
        top.addWidget(button("Import", self.load))
        top.addWidget(button("Export", self.export))
        top.addWidget(button("Read keyboard", self.read))
        body = row(root)
        body.setSpacing(16)
        view = QFrame()
        view.setObjectName("surface")
        body.addWidget(view,1)
        left = QVBoxLayout(view)
        left.setContentsMargins(18,18,18,18)
        nav = row(left)
        self.home_row = button("Home row mods…", self.preview_home_row)
        nav.addWidget(self.home_row)
        nav.addStretch()
        nav.addWidget(label("LAYER","tag"))
        self.layers = SegmentedBar(["Base","Fn","Dot"], self.switch)
        self.layers.setFixedWidth(265)
        nav.addWidget(self.layers)
        self.board = Board()
        self.board.profile = (5<<16,0)
        self.board.editable = True
        self.board.selected.connect(self.select)
        self.board.swapped.connect(self.swap)
        left.addWidget(self.board,1)
        left.addWidget(label("Click a key to edit it. Drag between keys to swap. Amber marks show draft changes."))
        controls = row(left)
        self.undo = button("Undo", lambda:self.travel(self.history,self.future))
        self.redo = button("Redo", lambda:self.travel(self.future,self.history))
        controls.addWidget(self.undo)
        controls.addWidget(self.redo)
        controls.addStretch()
        controls.addWidget(button("Advanced actions", self.actions))
        controls.addWidget(button("Enhanced defaults", self.defaults))
        controls.addWidget(button("Revert", lambda:self.replace(deepcopy(self.original))))
        for key,btn in [(QKeySequence.StandardKey.Undo,self.undo),(QKeySequence.StandardKey.Redo,self.redo)]:
            QShortcut(QKeySequence(key),self).activated.connect(btn.click)
        panel = QFrame()
        panel.setObjectName("panel")
        panel.setFixedWidth(324)
        body.addWidget(panel)
        side = QVBoxLayout(panel)
        side.setContentsMargins(16,16,16,16)
        side.setSpacing(9)
        self.location = label("", "accent")
        self.binding = label("", "title")
        side.addWidget(self.location)
        side.addWidget(self.binding)
        self.category = QComboBox()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Find a key or action")
        self.list = QListWidget()
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.hold = QComboBox()
        self.hold.setAccessibleName("Modifier or hold behavior")
        self.hint = label("")
        for control in (self.category,self.search,self.list,self.hold,self.hint):
            side.addWidget(control, int(control is self.list))
        self.assign = button("Assign to key", self.assign_key)
        side.addWidget(self.assign)
        self.category.currentIndexChanged.connect(self.filter)
        self.search.textChanged.connect(self.filter)
        self.list.currentRowChanged.connect(self.options)
        self.list.itemDoubleClicked.connect(self.assign_key)
        self.search.returnPressed.connect(self.assign_key)
        foot = row(root)
        self.status = label("")
        foot.addWidget(self.status,1)
        foot.addWidget(button("Close",self.reject))
        self.apply = button("Review & apply",self.review,"action",ActionButton)
        foot.addWidget(self.apply)
        self.layers.group.button(layer).setChecked(True)
        self.reset(parent.snapshot or keymap.reference())
        self.status.setText("Choose Read keyboard to load your layout. Companion will show you how to unlock it." if not parent.snapshot
                            else "Edits stay on this computer until you apply them.")

    def actions(self):
        dialog = ActionsDialog(self)
        dialog.exec()
        dialog.deleteLater()

    def backups(self):
        root = backup_folder()
        if root.is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(root)))
        else:
            self.status.setText("The first save creates a private backup of your previous layout.")

    def reset(self, snapshot):
        self.original = snapshot
        self.draft = deepcopy(snapshot)
        self.history.clear()
        self.future.clear()
        self.home_row.setEnabled({"Mod-Tap", "Key Press"} <= keymap.ids(snapshot).keys()
                                 and snapshot["layers"][0]["id"] == 0)
        self.catalog = list(keymap.choices(snapshot))
        self.category.blockSignals(True)
        self.category.clear()
        self.category.addItems(["All actions", *dict.fromkeys(g for g,_,_ in self.catalog)])
        self.category.blockSignals(False)
        self.search.clear()
        self.filter()
        self.refresh()

    def filter(self):
        query = self.search.text().casefold().strip()
        names = self.original["behaviors"]
        self.results = [(g,t,b) for g,t,b in self.catalog
                        if (not self.category.currentIndex() or self.category.currentText()==g)
                        and query in f"{t} {g} {names[b[0]]}".casefold()]
        self.results.sort(key=lambda item:item[1].casefold()!=query)
        self.list.clear()
        for group,title,_ in self.results:
            self.list.addItem(title + ("    ·    " + group if not self.category.currentIndex() else ""))
        self.list.setCurrentRow(0)
        self.options()

    def options(self):
        index = self.list.currentRow()
        self.assign.setEnabled(index >= 0)
        self.hold.clear()
        behavior = self.original["behaviors"][self.results[index][2][0]] if index >= 0 else ""
        self.hint.setText(TYPING_HELP.get(behavior, ""))
        self.hint.setVisible(bool(self.hint.text()))
        keyboard = index >= 0 and self.results[index][0]=="Keyboard"
        self.hold.setVisible(keyboard)
        if not keyboard:
            return
        self.hold.addItem("Plain key")
        names = keymap.ids(self.original)
        for i,mod in enumerate(keymap.MODS):
            self.hold.addItem(mod+" + key", ("Key Press",1 << (24+i)))
        if "Mod-Tap" in names:
            for i,mod in enumerate(keymap.MODS):
                self.hold.addItem("Hold "+mod+"  /  tap key", ("Mod-Tap",0x700e0+i))
        if "Layer-Tap" in names:
            for layer in self.original["layers"]:
                self.hold.addItem("Hold "+layer["name"]+"  /  tap key", ("Layer-Tap",layer["id"]))

    def switch(self, index):
        self.index = index
        self.refresh()

    def select(self, pos):
        self.pos = pos
        self.refresh()

    def describe(self,b):
        names = self.draft["behaviors"]
        name = names.get(b[0], "Unknown")
        if name in ("Mod-Tap","Layer-Tap"):
            hold = keymap.MODS[b[1]-0x700e0] if name=="Mod-Tap" and 0x700e0<=b[1]<=0x700e7 else f"Layer {b[1]}"
            return f"Hold {hold} / tap {keymap.USAGE.get(b[2]&65535, '?')}"
        if name == "Key Press":
            code = b[1]&65535
            title = keymap.MODS[code-224] if 224<=code<232 and b[1]>>16&255==7 else legend(names,b).lstrip("+")
            return " + ".join([m for i,m in enumerate(keymap.MODS) if b[1] & (1<<(24+i))]+[title])
        return next((title for _,title,key in self.catalog if key==b),f"{name} ({b[1]}, {b[2]})")

    def refresh(self):
        changes = keymap.changes(self.original,self.draft)
        layer = self.draft["layers"][self.index]
        self.board.labels = legends(self.draft)
        self.board.selection = self.pos
        self.board.changed = {i for l,i,_,_ in changes if l==layer["id"]}
        self.board.set_layer(self.index)
        self.board.wake()
        self.location.setText(f"{layer['name'].upper()}   /   {KEYS[self.pos]}   /   {self.pos+1:02d}")
        self.binding.setText(self.describe(layer["bindings"][self.pos]))
        self.undo.setEnabled(bool(self.history))
        self.redo.setEnabled(bool(self.future))
        live = bool(self.original.get("identity"))
        self.source.setText((self.original["controller"] if live else "Offline draft") + f"   /   {len(changes)} changed")
        self.apply.setEnabled(bool(changes) and live)

    def replace(self, draft):
        if draft != self.draft:
            self.history.append(self.draft)
            self.future.clear()
            self.draft = draft
            self.refresh()

    def travel(self, source, dest):
        if source:
            dest.append(self.draft)
            self.draft = source.pop()
            self.refresh()

    def swap(self, a, b):
        draft = deepcopy(self.draft)
        keys = draft["layers"][self.index]["bindings"]
        keys[a],keys[b] = keys[b],keys[a]
        self.pos = b
        self.replace(draft)
        self.refresh()

    def assign_key(self):
        index = self.list.currentRow()
        if index < 0:
            return
        group, _, binding = self.results[index]
        if group == "Keyboard" and self.hold.currentData():
            name, param = self.hold.currentData()
            binding = ([binding[0],param | binding[1],0] if name=="Key Press" else
                       [keymap.ids(self.draft)[name], param, binding[1]])
        draft = deepcopy(self.draft)
        draft["layers"][self.index]["bindings"][self.pos] = binding
        self.replace(draft)

    def defaults(self):
        try:
            self.replace(keymap.defaults(self.original))
        except ValueError as error:
            self.status.setText(str(error))

    def preview_home_row(self):
        try:
            draft = keymap.home_row_mods(self.draft)
            keymap.validate(self.original, draft)
        except ValueError as error:
            self.status.setText(str(error))
            return
        edits = keymap.changes(self.draft, draft)
        remove = self.draft["behaviors"][edits[0][3][0]] == "Key Press"
        title = "Remove home row mods" if remove else "Add home row mods"
        rows = [f"{self.describe(old)}  →  {self.describe(new)}" for _,_,old,new in edits]
        note = ("Only the holds will be removed." if remove else
                "Tap to type. Overlapping keystrokes can trigger a modifier early.")
        answer = QMessageBox.question(
            self, "Home row mods", f"{title} on Base in this draft?\n\n" + "\n".join(rows)
            + f"\n\n{note}\nUse Undo to revert this group before applying.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel)
        if answer == QMessageBox.StandardButton.Yes:
            self.layers.group.button(0).setChecked(True)
            self.index = 0
            self.pos = edits[0][1]
            self.replace(draft)

    def export(self):
        name,_ = QFileDialog.getSaveFileName(self,"Save keymap profile","Hatsu-layout.json","JSON (*.json)")
        if name:
            try:
                Path(name).write_text(json.dumps(keymap.profile(self.draft), indent=2),encoding="utf8")
                self.status.setText("Draft exported. You can import it after reading the keyboard.")
            except OSError as error:
                self.status.setText(str(error))

    def load(self):
        name,_ = QFileDialog.getOpenFileName(self,"Import layout","","JSON (*.json)")
        if name:
            try:
                if Path(name).stat().st_size > 131072:
                    raise ValueError("Oversized layout.")
                data = json.loads(Path(name).read_text(encoding="utf8"))
                self.replace(keymap.load_profile(self.original,data))
                self.status.setText("Profile loaded into the draft. Review before applying.")
            except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError) as error:
                self.status.setText(f"Incompatible layout or behavior. {error}")

    def review(self):
        try:
            keymap.validate(self.original,self.draft)
        except ValueError as e:
            self.status.setText(str(e))
            return
        edits = keymap.changes(self.original,self.draft)
        names = {l["id"]:l["name"] for l in self.draft["layers"]}
        rows = [f"{names[l]} · {KEYS[i]} ({i+1})    {self.describe(a)} → {self.describe(b)}" for l,i,a,b in edits]
        box = QMessageBox(self)
        box.setWindowTitle("Review layout")
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(f"Save {len(rows)} changes to {self.original['controller']}?")
        box.setInformativeText("\n".join(rows[:6]) + ("\nSee details for all changes." if len(rows)>6 else "") +
                               "\n\nRelease all keys. Companion will back up the current layout first.")
        if len(rows)>6:
            box.setDetailedText("\n".join(rows))
        box.setStandardButtons(QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        if box.exec()==QMessageBox.StandardButton.Save:
            self.run(save,self.original,self.draft)

    def discard(self):
        return self.draft == self.original or QMessageBox.question(
            self, "Unsaved keymap", "Discard the local draft? Export it first to keep a copy.",
            QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel)==QMessageBox.StandardButton.Discard

    def read(self):
        if not self.original.get("identity") or self.discard():
            self.run(device.read_layout)

    def run(self, fn, *args):
        self.saving = fn is save
        self.retrying = not self.saving and bool(args)
        self.status.setText("Checking, saving and verifying…" if self.saving else "Reading the keyboard…")
        self.setEnabled(False)
        self.job = self.pool.submit(fn,*args)
        self.timer.start(60)

    def finish(self):
        if not self.job.done():
            return
        self.timer.stop()
        job,self.job = self.job,None
        self.setEnabled(True)
        try:
            result = job.result()
            if len(result["layers"]) < 3:
                raise ValueError("Expected at least three Hatsu layers.")
            saved = result is self.draft
            carry = not self.original.get("identity") and self.original != self.draft
            if carry:
                staged = keymap.rebase(self.original,self.draft,result)
            self.confirmed = result
            self.reset(result)
            if carry:
                self.replace(staged)
            self.status.setText("Saved and verified. Try the changed keys." if saved else "Read complete. Changes stay local until you apply.")
        except device.UnlockRequired as error:
            if self.retrying:
                self.status.setText("Still locked. Check your output and read again.")
            elif not unlock.guide(self, error.endpoint):
                self.status.setText("Unlock canceled. Your draft is unchanged.")
            elif self.saving:
                self.status.setText("Unlocked. Review and apply your draft again.")
            else:
                self.run(device.read_layout, error.endpoint)
        except Exception as error:
            self.status.setText(str(error))

    def reject(self):
        if not self.job and self.discard():
            super().reject()

    def closeEvent(self, event):
        if self.job:
            event.ignore()
        else:
            super().closeEvent(event)
