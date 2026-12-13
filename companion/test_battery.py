import csv
from pathlib import Path
import struct
import tempfile
from unittest import TestCase
from unittest.mock import patch

from battery import History,decode_sample,readings
import device


class BatteryTests(TestCase):
    def test_measurements(self):
        sample = struct.pack(">HHBB",12000,80*256+128,0x14,64)
        self.assertEqual(decode_sample(sample),(80.5,3.66,12000,20608,"Fast charge",20,"Read OK"))
        for i,phase in enumerate(("Not charging","Pre-charge","Fast charge","Terminated")):
            self.assertEqual(decode_sample(sample[:4]+bytes([i*8+4,64]))[4],phase)

    def test_zero_and_gaps(self):
        state = dict(split=True,right=0,left=99)
        self.assertIsNone(readings(state)[1][0])
        state.update(samples=(bytes(6),bytes([40,0,0,0,4,64])))
        self.assertEqual(readings(state)[1][0],0)
        self.assertIsNone(readings(state)[0][0])
        state.update(split=False)
        self.assertEqual(readings(state)[1][-1],"Split offline")
        self.assertEqual(decode_sample(bytes([0,0,0,0,0,128]))[-1],"Stale sample")

    def test_io_and_range(self):
        for flag,col in ((1,1),(2,0),(4,4),(8,4),(16,1),(32,0)):
            result = decode_sample(struct.pack(">HHBB",12000,512,20,64|flag))
            self.assertIsNone(result[col])
            self.assertNotEqual(result[-1],"Read OK")
        invalid = decode_sample(struct.pack(">HHBB",16384,25601,0,64))
        self.assertEqual(invalid[:2],(None,None))
        self.assertEqual(invalid[2:4],(16384,25601))

    def test_read_only(self):
        with patch.object(device.hid,"device") as factory:
            dev = factory.return_value
            normal = device.MAGIC+struct.pack("<I8B",3<<16,0,99,0,2,0,0,1,1)
            diag = normal[:11]+bytes([6])+normal[12:]
            dev.get_feature_report.side_effect = [normal,diag,diag,b"bad",diag,b"\x02HB\x01"+bytes(12)]
            self.assertNotIn("samples",device.exchange(b"path",diagnostics=True))
            self.assertNotIn("samples",device.exchange(b"path"))
            self.assertTrue(device.exchange(b"path",diagnostics=True)["report_error"])
            self.assertEqual(device.exchange(b"path",diagnostics=True)["samples"],(bytes(6),bytes(6)))
            dev.send_feature_report.assert_not_called()

    def test_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"test.jsonl"
            h = History(path)
            pair = readings(dict(split=True,left=99,right=0))
            for t in (1,4,12,32):
                h.record(t,pair)
            h.record(33,readings(None))
            h = History(path)
            self.assertEqual(len(h.rows),3)
            dest = path.with_suffix(".csv")
            h.export(dest)
            with dest.open(encoding="utf-8-sig") as f:
                records = list(csv.DictReader(f))
            self.assertEqual(records[0]["right_charge_pct"],"")
            self.assertEqual(records[-1]["left_status"],"Keyboard unavailable")
