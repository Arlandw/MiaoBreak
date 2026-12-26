from copy import deepcopy
import json
from unittest import TestCase
from unittest.mock import Mock, patch

from PySide6.QtWidgets import QApplication, QMessageBox, QWidget
from editor import Editor
import keymap
import layout


class TypingTests(TestCase):
    def setUp(self):
        self.stock = keymap.reference()
        self.ids = keymap.ids(self.stock)
        self.typing = {t:b for g,t,b in keymap.choices(self.stock) if g == "Typing"}

    def test_typing_bindings(self):
        draft = deepcopy(self.stock)
        keys = draft["layers"][1]["bindings"]
        for i, mod in enumerate(keymap.MODS):
            for action, name in (("One-shot", "Sticky Key"), ("Toggle", "Key Toggle")):
                binding = self.typing[f"{action} {mod}"]
                self.assertEqual(binding, [self.ids[name], 0x700e0 + i, 0])
        self.assertEqual(self.typing["Repeat Key"], [self.ids["Key Repeat"], 0, 0])
        self.assertEqual(self.typing["Grave/Escape"], [self.ids["Grave/Escape"], 0, 0])
        keys[:len(self.typing)] = self.typing.values()
        keymap.validate(self.stock, draft)
        self.assertEqual(len(set(layout.legends(draft)[1][:len(self.typing)])), len(self.typing))
        for binding in ([self.ids["Sticky Key"], 0x70004, 0],
                        [self.ids["Key Toggle"], 0x700e0, 1], [self.ids["Key Repeat"], 1, 0]):
            keys[0] = binding
            with self.assertRaisesRegex(ValueError, "Unsupported"):
                keymap.validate(self.stock, draft)

    def test_preserves_taps_and_other_edits(self):
        before = deepcopy(self.stock)
        keys = before["layers"][0]["bindings"]
        keys[13],keys[14] = keys[14],keys[13]
        before["layers"][1]["bindings"][2] = self.typing["Repeat Key"]
        draft = keymap.home_row_mods(before)
        edits = keymap.changes(before, draft)
        self.assertEqual([(layer,pos) for layer,pos,_,_ in edits],
                         [(0,i) for i in (13,14,15,16,19,20,21,22)])
        for (_,_,old,new), mod in zip(edits, [3,2,1,0,4,5,6,7]):
            self.assertEqual(new, [self.ids["Mod-Tap"], 0x700e0 + mod, old[1]])
        self.assertEqual(keymap.home_row_mods(draft), before)
        self.assertEqual(keymap.defaults(draft), self.stock)
        draft["layers"][2]["bindings"][7] = self.typing["One-shot Shift"]
        with self.assertRaisesRegex(ValueError, "Unlock"):
            keymap.validate(self.stock, draft)

    def test_incompatible_or_missing_behaviors(self):
        keys = self.stock["layers"][0]["bindings"]
        keys[22] = self.typing["Repeat Key"]
        with self.assertRaisesRegex(ValueError, "position 23"):
            keymap.home_row_mods(self.stock)
        self.assertEqual(keys[13], [self.ids["Key Press"], 0x70004, 0])
        self.stock["behaviors"][222] = "Sticky Key"
        del self.stock["behaviors"][self.ids["Key Repeat"]]
        del self.stock["behaviors"][self.ids["Mod-Tap"]]
        titles = [t for _,t,_ in keymap.choices(self.stock)]
        self.assertFalse(any(t.startswith("One-shot") for t in titles))
        self.assertNotIn("Repeat Key", titles)
        with self.assertRaisesRegex(ValueError, "Mod-Tap"):
            keymap.home_row_mods(self.stock)

    def test_offline_to_live_remaps_ids(self):
        draft = keymap.home_row_mods(self.stock)
        draft["layers"][1]["bindings"][:2] = [self.typing["Repeat Key"], self.typing["One-shot GUI"]]
        live = deepcopy(self.stock)
        live["behaviors"] = {k+40:v for k,v in live["behaviors"].items()}
        live = keymap.defaults(live)
        staged = keymap.rebase(self.stock, draft, live)
        self.assertEqual(layout.legends(staged), layout.legends(draft))
        self.assertEqual(keymap.load_profile(live, json.loads(json.dumps(keymap.profile(draft)))), staged)

    def test_preview_cancel_undo_and_search(self):
        app = QApplication.instance() or QApplication([])
        parent = QWidget()
        parent.pool = Mock()
        parent.snapshot = None
        editor = Editor(parent, layer=1)
        self.addCleanup(parent.deleteLater)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Cancel) as confirm:
            editor.home_row.click()
            self.assertEqual(editor.draft, self.stock)
            self.assertFalse(editor.history)
            self.assertIn("Hold Right Shift / tap K", confirm.call_args.args[2])
            confirm.return_value = QMessageBox.StandardButton.Yes
            editor.home_row.click()
            self.assertEqual(editor.index, 0)
            self.assertEqual(editor.board.changed, set(keymap.HOME_ROW))
            editor.undo.click()
            self.assertEqual(editor.draft, self.stock)
            editor.redo.click()
            editor.home_row.click()
            self.assertEqual(editor.draft, self.stock)
        for query, title in (("Sticky Key", "One-shot Ctrl"), ("Key Repeat", "Repeat Key")):
            editor.search.setText(query)
            editor.assign.click()
            self.assertEqual(editor.binding.text(), title)
            self.assertTrue(editor.hint.text())
        self.assertFalse(editor.apply.isEnabled())
        parent.pool.submit.assert_not_called()
        app.processEvents()
