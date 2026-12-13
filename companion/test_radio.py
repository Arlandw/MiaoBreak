import struct
import unittest

from radio import decode


class RadioTest(unittest.TestCase):
    def test_zero_saturation_and_missing_peer(self):
        header = b"\x03HR\x01"
        self.assertEqual(decode(header + struct.pack("<IHIH", 100000, 0, 71, 65535)),
                         ((100000, 0), (71, 65535)))
        self.assertEqual(decode(header + bytes(6) + b"\xff" * 6), ((0, 0), None))

    def test_reject_other_reports(self):
        for raw in (bytes(16), b"\x03HR\x01", b"\x02HB\x01" + bytes(12)):
            with self.assertRaises(ValueError):
                decode(raw)
