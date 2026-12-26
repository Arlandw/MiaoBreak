"""Mock USB endpoints only. Never send a settings report to hardware."""
from concurrent.futures import Future
from threading import Event
from types import SimpleNamespace
import actions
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

    def setUp(self):
        self.enterContext(patch("receiver_panel.ReceiverHistory.record", return_value=[]))

    def test_radio_report(self):
        report = device.RX_MAGIC + bytes([2, 0, 3, 1, 24, 6, 9, 30, 0, 2, 4, 0])
        radio = device.radio_status(report)
        self.assertEqual(radio["links"], (True, False))
        self.assertEqual(radio["intervals"], (30, None))
        self.assertEqual(radio["latencies"], (9, None))
        self.assertEqual(radio["disconnects"], (0, 2))
        self.assertEqual(radio["retries"], 4)
        for invalid in (report[:-1], bytes(16), device.RX_MAGIC + bytes([3]) + report[5:]):
            with self.assertRaises(ValueError):
                device.radio_status(invalid)

    def test_optional_radio_error_preserves_status(self):
        with patch.object(device, "feature_device") as open_hid:
            hid = open_hid.return_value
            for fault in (OSError("USB interrupted"), b"", bytes(16), None):
                raw = device.MAGIC + device.struct.pack("<IB7B", *device.DEFAULT, 87, 84, 35, 0, 0, 1, 1)
                hid.get_feature_report.side_effect = [raw, fault]
                state = device.exchange(b"rx")
                self.assertTrue(state["radio_error"])
                self.assertNotIn("radio", state)
                self.assertEqual((state["left"], state["right"]), (87, 84))
                self.assertEqual(state["profile"], device.DEFAULT)
            hid.send_feature_report.assert_not_called()

    def test_main_window_exit_drains_profile_clear(self):
        window = hatsu.Window(False)
        endpoint = (device.RECEIVER, b"rx")
        window.app_profiles.endpoint = endpoint
        busy, release = Event(), Event()

        def block_worker():
            busy.set()
            release.wait(3)

        with patch("app_profiles.exchange") as exchange:
            window.pool.submit(block_worker)
            try:
                self.assertTrue(busy.wait(2))
                window.close()
            finally:
                release.set()
                window.pool.shutdown(wait=True)
            exchange.assert_called_once_with(endpoint, 4)

    def test_performance_readback_and_lock(self):
        with patch.object(device, "controller", return_value=(device.RECEIVER, "COM9", b"rx")), \
                patch.object(device, "feature_device") as open_hid:
            hid = open_hid.return_value
            hid.send_feature_report.return_value = 16
            for flags in (3, 33, 34, 35):
                raw = device.MAGIC + device.struct.pack("<IB7B", *device.DEFAULT, 80, 85, flags, 0, 0, 1, 1)
                hid.get_feature_report.side_effect = [raw, raw, device.RX_MAGIC + bytes([1])+bytes(11)]
                if flags == 35:
                    self.assertEqual(device.set_performance(b"rx", 1)["radio"]["mode"], 1)
                else:
                    with self.assertRaises(ValueError):
                        device.set_performance(b"rx", 1)
            hid.send_feature_report.assert_called_once_with(device.RX_MAGIC + bytes([1, 1]) + bytes(10))
            with self.assertRaises(ValueError):
                device.set_performance(b"other", 1)

    def test_receiver_cannot_confirm_direct_update(self):
        with patch.object(device.hid, "enumerate", return_value=[endpoint(device.RECEIVER)]), \
                patch.object(device, "comports", return_value=[]):
            self.assertEqual(device.controller(), (device.RECEIVER, None, device.RECEIVER.encode()))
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

    def test_receiver_studio_matches_only_one_port(self):
        port = SimpleNamespace(vid=device.VID, pid=device.PID, serial_number=device.RECEIVER,
                               device="COM9")
        with patch.object(device.hid, "enumerate", return_value=[endpoint(device.RECEIVER)]), \
                patch.object(device, "comports", return_value=[port]) as ports:
            self.assertEqual(device.controller(), (device.RECEIVER, "COM9", device.RECEIVER.encode()))
            ports.return_value = [port, SimpleNamespace(**{**vars(port), "device": "COM10"})]
            self.assertIsNone(device.controller()[1])

    def test_receiver_actions_require_capability_unlock_and_both_links(self):
        with patch.object(device, "controller", return_value=(device.RECEIVER, "COM9", b"rx")), \
                patch.object(device, "feature_device") as feature, patch.object(actions, "transfer") as transfer:
            transfer.return_value = (actions.blank(), False)
            for flags in (3, 10, 9, 11):
                raw = device.MAGIC + device.struct.pack("<IB7B", *device.DEFAULT, 77, 85, flags, 0, 0, 1, 1)
                feature.return_value.get_feature_report.return_value = raw
                if flags == 11:
                    self.assertEqual(actions.exchange(with_path=True)[2], b"rx")
                else:
                    with self.assertRaises(ValueError):
                        actions.exchange()
            transfer.assert_called_once()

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
            self.assertTrue(window.details.isEnabled())
            self.assertEqual(window.details.text(), "Battery details" if name == device.DIRECT else "Battery & radio")
            self.assertEqual(window.update_button.isEnabled(), name == device.DIRECT)
            self.assertEqual(window.headings[0].text(),
                             "LEFT BATTERY" if name == device.DIRECT else "SLOT 1 BATTERY")
            self.assertEqual(window.readouts[1].text(), "91%")

    def test_sleep_and_real_zero(self):
        window = hatsu.Window(False)
        self.addCleanup(window.close)
        for a, b, linked, expected in [
            (88, 85, True, ("88%", "85%")),
            (88, 255, False, ("88%", "—")),
            (255, 255, False, ("—", "—")),
            (255, 84, False, ("—", "84%")),
            (0, 84, True, ("0%", "84%")),
            (87, 0, True, ("87%", "0%")),
        ]:
            job = Future()
            job.set_result((device.RECEIVER, "COM9", b"rx", dict(profile=device.DEFAULT,
                            host=0, left=a, right=b, unlocked=True, split=linked)))
            window.pending = "scan", job
            window.tick()
            self.assertEqual(tuple(w.text() for w in window.readouts[:2]), expected)
            self.assertEqual(window.apply.isEnabled(), linked)
