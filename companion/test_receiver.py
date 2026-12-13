"""Mock USB endpoints only. Never send a settings report to hardware."""
from concurrent.futures import Future
from unittest import TestCase
from unittest.mock import patch
import device
import hatsu


def endpoint(name):
    return dict(product_string=name, interface_number=2, serial_number=name,
                usage_page=0xff53, usage=1, path=name.encode())


class Receiver(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = hatsu.QApplication.instance() or hatsu.QApplication([])

    def test_receiver_cannot_confirm_direct_update(self):
        with patch.object(device.hid, "enumerate", return_value=[endpoint(device.RECEIVER)]), \
                patch.object(device, "comports", return_value=[]):
            self.assertEqual(device.controller(), (device.RECEIVER, None, b"Hatsu Receiver"))
            self.assertEqual(device.discover(), (False, None, None))

    def test_ambiguous_usb_and_device_swap(self):
        with patch.object(device.hid, "enumerate", return_value=[
                endpoint(device.RECEIVER), endpoint(device.DIRECT)]):
            with self.assertRaises(ValueError):
                device.controller()
        with patch.object(device, "controller", return_value=(device.RECEIVER, None, b"new")), \
                patch.object(device, "exchange") as exchange:
            with self.assertRaises(ValueError):
                hatsu.scan(device.DEFAULT, expected=(device.DIRECT, b"old"))
            exchange.assert_not_called()

    def test_two_slots_and_direct_controls(self):
        window = hatsu.Window(False)
        self.addCleanup(window.close)
        for name, linked in [(device.RECEIVER, False), (device.RECEIVER, True),
                             (device.DIRECT, True)]:
            job = Future()
            job.set_result((name, "COM4", b"test", dict(profile=device.DEFAULT, host=0,
                            left=77, right=91, unlocked=True, split=linked)))
            window.pending = "scan", job
            window.tick()
            self.assertIn(name, window.usb.text())
            self.assertEqual(window.apply.isEnabled(), linked)
            self.assertEqual(window.details.isEnabled(), name == device.DIRECT)
            self.assertEqual(window.update_button.isEnabled(), name == device.DIRECT)
            self.assertEqual(window.headings[0].text(),
                             "LEFT BATTERY" if name == device.DIRECT else "SLOT 1 BATTERY")
            self.assertEqual(window.readouts[1].text(), "91%")
