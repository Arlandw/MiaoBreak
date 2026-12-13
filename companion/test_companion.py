import unittest
from unittest.mock import patch, MagicMock
import struct
from hatsu import QApplication, Window, device, BASE, verify_pair, PAIR, identify
from board import KEYS,FN,CONTROL,COORDS
from effects import PINS,level


class Checks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_baseline(self):
        apps = verify_pair(BASE)
        for side,(name,_) in PAIR.items():
            self.assertEqual(identify(apps[name], apps), (side,name))

    def test_profiles(self):
        w = Window(False)
        for m in device.MODES:
            for sleep in range(4):
                profile = (m<<16 | 0x8123 | 2<<24 | sleep<<20, sleep)
                w.show_profile(profile)
                self.assertEqual(w.board.profile, profile)
        self.assertFalse(w.apply.isEnabled())
        w.close()

    def test_layout(self):
        for keys in (KEYS,FN,CONTROL,COORDS,PINS):
            self.assertEqual(len(keys),52)
        for k in range(52):
            self.assertEqual(level(4,k,PINS[k][1],{},False),72)
            self.assertEqual(level(13,k,0,{k:0},False),72)
            self.assertEqual(level(10,k,0,{k:24},False),0)
        self.assertEqual(level(10,11,0,{0:0},False),0)

    def test_hid(self):
        def reply(flags,word):
            return device.MAGIC+struct.pack("<I8B",word,0,96,70,flags,0,0,1,1)
        with patch.object(device.hid,"device") as factory:
            dev = factory.return_value
            for flags in (0,1,2):
                dev.get_feature_report.return_value = reply(flags,3<<16)
                with self.assertRaises(ValueError):
                    device.exchange(b"path",device.DEFAULT)
            dev.send_feature_report.assert_not_called()
            dev.get_feature_report.side_effect = [reply(3,3<<16),reply(3,4<<16)]
            dev.send_feature_report.return_value = 16
            state = device.exchange(b"path",device.DEFAULT)
            self.assertEqual(state["profile"],device.DEFAULT)
            dev.send_feature_report.assert_called_once_with(device.MAGIC+struct.pack("<I8x",4<<16))

    def test_invalid(self):
        for word,index in [(0,0),(4<<16|9,0),(4<<16,4),(7<<16,0),(1<<31,0),(4<<16,True)]:
            with self.assertRaises(ValueError):
                device.validate(word,index)
        with self.assertRaises(ValueError):
            device.rpc(None,1,3,4)
        with self.assertRaises(ValueError):
            list(device.fields(b"\x0a\x04\x00"))

    def test_studio(self):
        port = MagicMock()
        port.in_waiting = 20
        port.write.side_effect = len
        port.read.return_value = bytes.fromhex("ab 12 00 ad ab 0a 06 08 02 1a 02 10 01 ad")
        self.assertEqual(device.rpc(port,2,3,2),1)
        port.write.assert_called_once_with(bytes.fromhex("ab 08 02 1a 02 10 01 ad"))
