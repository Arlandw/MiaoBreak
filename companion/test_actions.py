import unittest
from unittest.mock import Mock,patch
from concurrent.futures import ThreadPoolExecutor
from PySide6.QtWidgets import QApplication,QWidget
import actions
import keymap
import layout
from action_editor import ActionsDialog


def sample():
    p = actions.blank()
    p["macros"][1] = ["Ctrl+C Alt+Tab Ctrl+Shift+V Space Play",35]
    p["dances"][3] = ["Esc Tab Win+E",215]
    p["combos"][0] = [0,50,1,40,"Shift+A"]
    p.update(mt=175,lt=240)
    return p


class Profiles(unittest.TestCase):
    def test_profile(self):
        raw = actions.encode(sample())
        self.assertEqual(len(raw),324)
        self.assertEqual(actions.decode(raw),sample())
        for k in actions.NAMES:
            self.assertEqual(actions.parse(actions.describe(k)),k)

    def test_bounds(self):
        for name,bad in [("mt",74),("lt",601),("macros", [["A "*13,30]]*4),
                         ("dances",[["Esc",200]]*4),("combos",[[51,50,1,40,"A"]]*5),
                         ("combos",[[0,48,0,40,"A"]]*5),("combos",[[1,2,1,40,"A"]]*5)]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                actions.encode(dict(sample(),**{name:bad}))
        for token in ("Ctrl+Play","Ctrl+Ctrl+X","Reset","&bootloader","Dot"):
            with self.assertRaises(ValueError):
                actions.parse(token)

    def test_slots_require_device_support(self):
        p = keymap.reference()
        self.assertFalse(any(g=="Macros" for g,_,_ in keymap.choices(p)))
        p["behaviors"].update({81:"Hatsu Macro 1",82:"Hatsu Dance 3"})
        slots = [b for g,_,b in keymap.choices(p) if g in ("Macros","Tap dance")]
        self.assertEqual([layout.label(p["behaviors"],b) for b in slots],["M1","TD3"])

    def test_ui(self):
        app = QApplication.instance() or QApplication([])
        parent = QWidget()
        with ThreadPoolExecutor(1) as parent.pool:
            d = ActionsDialog(parent)
            d.fill(sample())
            self.assertEqual(d.values(),sample())
            self.assertFalse(d.apply.isEnabled())
            for pending in (True,False):
                d.saving = True
                d.job = Mock()
                d.job.result.return_value = sample(),pending,b"endpoint"
                d.finish()
                self.assertEqual("Dot + W" in d.status.text(),pending)
                self.assertEqual("active now" in d.status.text(),not pending)
            d.mt.setValue(225)
            d.job = Mock()
            d.job.result.side_effect = actions.ActionsBusy("Try again")
            d.finish()
            self.assertTrue(d.apply.isEnabled())
            self.assertEqual(d.previous,actions.encode(sample()))
            self.assertEqual(d.mt.value(),225)
            d.clear(0)
            d.reset_timing()
            self.assertEqual(d.values()["combos"],actions.blank()["combos"])
            self.assertEqual(d.values()["mt"],200)
            d.deleteLater()
            app.processEvents()

    def test_unavailable_and_locked_never_send(self):
        for flag in (1,8):
            hid = Mock()
            hid.get_feature_report.return_value = actions.device.MAGIC + bytes([0,0,3,0,0,99,99,flag,0,0,1,1])
            with patch("device.controller",return_value=("Hatsu Left","COM3",b"path")), \
                 patch("device.hid.device",return_value=hid), self.assertRaises(ValueError):
                actions.exchange()
            hid.send_feature_report.assert_not_called()
            hid.close.assert_called_once()

    def test_bad_cursor_or_crc(self):
        for mode in ("cursor","crc"):
            dev = Mock()
            dev.send_feature_report.return_value = 16
            replies = [bytes([4,1,0,0])+bytes(12)]
            replies.extend(bytes([4,1,i if mode=="crc" else 2,0])+bytes(12) for i in range(1,28))
            dev.get_feature_report.side_effect = replies
            with self.assertRaises(IOError):
                actions.transfer(dev)
